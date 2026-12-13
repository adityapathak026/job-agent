"""Telegram: approvals and action items on the phone.

One bot per instance (TELEGRAM_BOT_TOKEN). Each user links their own chat with a one-time
code from Settings; the bot only ever acts on a chat that is bound to a user, and every
action it performs is recorded on the application's timeline as coming from Telegram.
Long polling, so no public URL is needed."""

from __future__ import annotations

import asyncio
import html
import logging
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.profile_schema import Profile
from app.db.models import Application, ChatMessage, GlobalFlag, HumanTask, User, utcnow
from app.db.session import SessionLocal

log = logging.getLogger(__name__)
API = "https://api.telegram.org/bot{token}/{method}"
LINK_TTL = timedelta(minutes=15)


def enabled() -> bool:
    return bool(settings.telegram_bot_token)


async def call(method: str, **payload):
    async with httpx.AsyncClient(timeout=40) as c:
        r = await c.post(API.format(token=settings.telegram_bot_token, method=method), json=payload)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"telegram {method}: {data.get('description', r.text[:120])}")
    return data["result"]


async def bot_username() -> str:
    try:
        return (await call("getMe")).get("username", "")
    except Exception as e:
        log.warning("telegram getMe failed: %s", e)
        return ""


# ---------------------------------------------------------------- linking

def new_link_code(user: User) -> str:
    user.telegram_link_code = secrets.token_urlsafe(9)
    user.telegram_link_expires = utcnow() + LINK_TTL
    return user.telegram_link_code


def _link_by_code(db: Session, code: str, chat_id: str, username: str) -> User | None:
    u = db.scalar(select(User).where(User.telegram_link_code == code))
    if not u:
        return None
    exp = u.telegram_link_expires
    if exp and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if not exp or exp < utcnow():
        return None
    # one chat per user, one user per chat
    for other in db.scalars(select(User).where(User.telegram_chat_id == chat_id)).all():
        other.telegram_chat_id, other.telegram_username = "", ""
    u.telegram_chat_id, u.telegram_username = chat_id, username
    u.telegram_link_code, u.telegram_link_expires = "", None
    return u


def _user_for_chat(db: Session, chat_id: str) -> User | None:
    return db.scalar(select(User).where(User.telegram_chat_id == chat_id)) if chat_id else None


# ---------------------------------------------------------------- outbound

def _e(s) -> str:
    return html.escape(str(s or ""))


def task_message(t: HumanTask, app: Application | None) -> tuple[str, list[list[dict]]]:
    """Text (HTML) and inline keyboard for a task. Pure, so it is testable."""
    base = settings.base_url.rstrip("/")
    p = t.payload or {}
    email = p.get("email")
    head = {"review": "Approval needed", "question": "Question for you", "login": "Login needed",
            "captcha": "Captcha", "setup": "Set-up needed"}.get(t.kind, "Needs you")
    lines = [f"<b>{_e(head)}</b>", _e(t.title)]
    if app:
        lines.append(f"{_e(app.posting.company)} — {_e(app.posting.title)}" + (f" · match {app.score}" if app.score is not None else ""))
    if email:
        lines.append(f"<i>To {_e(email.get('to'))}: {_e(email.get('subject'))}</i>")
        body = str(email.get("body") or "")
        lines.append(_e(body[:600] + ("…" if len(body) > 600 else "")))
    elif t.kind == "review" and p.get("answers"):
        shown = [f"{_e(k)}: <b>{_e(v)}</b>" for k, v in list(p["answers"].items())[:5] if not str(k).startswith("_")]
        if shown:
            lines.append("Form answers: " + "; ".join(shown))
    elif t.kind == "question":
        lines.append("Reply to this message with your answer" + (f" (options: {_e(', '.join(p.get('options') or []))})" if p.get("options") else "") + ".")
    elif t.kind == "setup" and p.get("hint"):
        lines.append(_e(p["hint"]))
    link = f"{base}/tasks?focus={t.id}"
    if app:
        link = f"{base}/pipeline?open={app.id}"
    lines.append(f'<a href="{link}">Open in the dashboard</a>' + (f' · <a href="{_e(p.get("url"))}">posting</a>' if p.get("url") else ""))
    rows: list[list[dict]] = []
    manual = "manual" in (t.title or "").lower()
    if t.kind == "review" and not manual:
        rows.append([{"text": "✅ Send e-mail" if email else "✅ Approve", "callback_data": f"approve:{t.id}"},
                     {"text": "✖ Skip", "callback_data": f"skip:{t.id}"}])
    elif t.kind == "review" and manual:
        rows.append([{"text": "I applied", "callback_data": f"done:{t.id}"}, {"text": "✖ Skip", "callback_data": f"skip:{t.id}"}])
    elif t.kind in ("login", "captcha", "setup"):
        rows.append([{"text": "Done", "callback_data": f"done:{t.id}"}])
    return "\n".join(lines), rows


async def send(db: Session, user: User, text: str, rows: list[list[dict]] | None = None, task_id: int | None = None) -> bool:
    if not enabled() or not user.telegram_chat_id:
        return False
    payload = {"chat_id": user.telegram_chat_id, "text": text[:4000], "parse_mode": "HTML", "disable_web_page_preview": True}
    if rows:
        payload["reply_markup"] = {"inline_keyboard": rows}
    try:
        res = await call("sendMessage", **payload)
    except Exception as e:
        log.warning("telegram send to user %s failed: %s", user.id, e)
        return False
    db.add(ChatMessage(user_id=user.id, chat_id=user.telegram_chat_id, message_id=int(res.get("message_id", 0)), task_id=task_id))
    return True


async def notify_pending_tasks(db: Session, user: User) -> int:
    """Push every open task not yet pushed. Idempotent."""
    if not enabled() or not user.telegram_chat_id:
        return 0
    prof = Profile.model_validate(user.profile.data or {}) if user.profile else Profile()
    if not prof.submission.telegram_tasks:
        return 0
    n = 0
    for t in db.scalars(select(HumanTask).where(HumanTask.user_id == user.id, HumanTask.resolved.is_(False),
                                               HumanTask.notified_at.is_(None)).order_by(HumanTask.id)).all():
        app = db.get(Application, t.application_id) if t.application_id else None
        text, rows = task_message(t, app)
        if await send(db, user, text, rows, task_id=t.id):
            t.notified_at = utcnow()
            n += 1
    db.commit()
    return n


async def notify_run_summary(db: Session, user: User, report: str) -> None:
    prof = Profile.model_validate(user.profile.data or {}) if user.profile else Profile()
    if prof.submission.telegram_run_summary and user.telegram_chat_id:
        await send(db, user, "<b>Run finished</b>\n" + _e(report))
        db.commit()


# ---------------------------------------------------------------- inbound

async def _resolve_from_chat(db: Session, user: User, task_id: int, action: str, answer: str | None = None) -> str:
    from app.api.runs import Resolve, resolve
    t = db.get(HumanTask, task_id)
    if not t or t.user_id != user.id:
        return "That task is not yours."
    if t.resolved:
        return "Already handled."
    body = {"approve": {"approve": True}, "skip": {"approve": False}, "done": {"done": True}, "answer": {"answer": answer}}[action]
    r = resolve(task_id, Resolve(**body), user=user, db=db)
    app = db.get(Application, t.application_id) if t.application_id else None
    if app:
        app.move(app.status, f"{action} from Telegram")
        db.commit()
    err = (t.resolution or {}).get("error")
    label = {"approve": "Approved" if not (t.payload or {}).get("email") else ("Sent" if (t.resolution or {}).get("sent") else "Approved"),
             "skip": "Skipped", "done": "Marked done", "answer": "Answer saved"}[action]
    return f"{label}." + (f" But: {err}" if err else "") + (" It goes out on the next run." if action == "approve" and not (t.payload or {}).get("email") else "")


async def _handle_update(upd: dict) -> None:
    db = SessionLocal()
    try:
        if "callback_query" in upd:
            cq = upd["callback_query"]
            chat_id = str(cq["message"]["chat"]["id"])
            user = _user_for_chat(db, chat_id)
            data = cq.get("data") or ""
            if not user:
                await call("answerCallbackQuery", callback_query_id=cq["id"], text="This chat is not linked to an account.")
                return
            action, _, tid = data.partition(":")
            if action in ("approve", "skip", "done") and tid.isdigit():
                msg = await _resolve_from_chat(db, user, int(tid), action)
                await call("answerCallbackQuery", callback_query_id=cq["id"], text=msg[:190])
                try:
                    await call("editMessageText", chat_id=chat_id, message_id=cq["message"]["message_id"],
                               text=(cq["message"].get("text") or "") + f"\n\n— {msg}", disable_web_page_preview=True)
                except Exception:
                    pass
            return
        m = upd.get("message")
        if not m or "text" not in m:
            return
        chat_id, text = str(m["chat"]["id"]), m["text"].strip()
        username = (m.get("from") or {}).get("username", "")
        if text.startswith("/start"):
            code = text.split(maxsplit=1)[1].strip() if " " in text else ""
            u = _link_by_code(db, code, chat_id, username) if code else None
            db.commit()
            await call("sendMessage", chat_id=chat_id, text=("Linked. Approvals, questions and logins will arrive here; use the buttons or reply to a question." if u else
                       "This bot is private to a job-agent instance. Open the dashboard, Settings → Telegram, press Connect and use the link it gives you (codes expire after 15 minutes)."))
            return
        user = _user_for_chat(db, chat_id)
        if not user:
            await call("sendMessage", chat_id=chat_id, text="This chat is not linked. Connect it from Settings → Telegram in your dashboard.")
            return
        reply = m.get("reply_to_message")
        if reply:
            cm = db.scalar(select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.message_id == reply["message_id"]))
            if cm and cm.task_id:
                t = db.get(HumanTask, cm.task_id)
                if t and t.kind == "question" and not t.resolved:
                    msg = await _resolve_from_chat(db, user, t.id, "answer", text)
                    await call("sendMessage", chat_id=chat_id, text=msg)
                    return
        open_q = db.scalars(select(HumanTask).where(HumanTask.user_id == user.id, HumanTask.kind == "question", HumanTask.resolved.is_(False))).all()
        if text.lower() in ("/tasks", "tasks", "status"):
            n = db.scalar(select(HumanTask).where(HumanTask.user_id == user.id, HumanTask.resolved.is_(False)))
            await call("sendMessage", chat_id=chat_id, text=f"{'Something is' if n else 'Nothing is'} waiting on you. {settings.base_url}/tasks")
        elif len(open_q) == 1:
            msg = await _resolve_from_chat(db, user, open_q[0].id, "answer", text)
            await call("sendMessage", chat_id=chat_id, text=f"Taken as the answer to “{open_q[0].title}”. {msg}")
        else:
            await call("sendMessage", chat_id=chat_id, text="Reply directly to a question message to answer it, or use the buttons. Send /tasks for a status line.")
    except Exception as e:
        log.exception("telegram update failed: %s", e)
    finally:
        db.close()


async def poll_forever() -> None:
    """Long-poll getUpdates. The offset is persisted so a restart does not replay old taps."""
    if not enabled():
        return
    db = SessionLocal()
    try:
        f = db.get(GlobalFlag, "telegram_offset")
        offset = int(f.value) if f and f.value.isdigit() else 0
    finally:
        db.close()
    log.info("telegram: polling as @%s", await bot_username())
    while True:
        try:
            updates = await call("getUpdates", offset=offset, timeout=25, allowed_updates=["message", "callback_query"])
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("telegram poll error: %s", e)
            await asyncio.sleep(10)
            continue
        for upd in updates:
            offset = upd["update_id"] + 1
            await _handle_update(upd)
        if updates:
            db = SessionLocal()
            try:
                f = db.get(GlobalFlag, "telegram_offset") or GlobalFlag(key="telegram_offset")
                f.value = str(offset)
                db.add(f)
                db.commit()
            finally:
                db.close()
