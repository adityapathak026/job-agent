import json
from pathlib import Path

from app.core.preflight import GateContext, adjudicate
from app.core.profile_schema import Profile

FX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FX / name).read_text())


def test_flipkart_resume_less_is_blocked():
    blocks, _ = adjudicate(load("probe_flipkart_no_resume.json"), Profile(), GateContext())
    assert any(b.startswith("resume-unconfirmed") for b in blocks)


def test_healthy_linkedin_flow_passes_with_weak_resume_warning():
    blocks, warns = adjudicate(load("probe_linkedin_ok.json"), Profile(), GateContext())
    assert blocks == []
    assert not any(w.startswith("resume-weak") for w in warns)  # selected card = strong


def test_sdui_stall_blocked():
    blocks, _ = adjudicate(load("probe_sdui_stall.json"), Profile(), GateContext())
    assert any(b.startswith("sdui-stall") for b in blocks)
    assert any(b.startswith("no-submit-button") for b in blocks)


def test_mode_cap_duplicate_blocks():
    p = load("probe_linkedin_ok.json")
    assert any(b.startswith("dry_run") for b in adjudicate(p, Profile(), GateContext(mode="dry_run"))[0])
    assert any(b.startswith("approve_each") for b in adjudicate(p, Profile(), GateContext(mode="approve_each"))[0])
    assert adjudicate(p, Profile(), GateContext(mode="approve_each", approved_by_human=True))[0] == []
    assert any(b.startswith("daily-cap") for b in adjudicate(p, Profile(), GateContext(applied_today=8))[0])
    assert any(b.startswith("duplicate") for b in adjudicate(p, Profile(), GateContext(is_duplicate=True))[0])


def test_pii_payment_and_captcha_block():
    p = load("probe_linkedin_ok.json")
    p["dangerHits"] = ["pan card", "date of birth"]
    blocks, warns = adjudicate(p, Profile(), GateContext())
    assert any("pan card" in b for b in blocks)
    assert any("date of birth" in w for w in warns)
    p["dangerHits"], p["captcha"] = [], True
    assert any(b.startswith("captcha") for b in adjudicate(p, Profile(), GateContext())[0])


def test_unknown_required_question_is_warned_and_unfilled_blocked():
    p = load("probe_linkedin_ok.json")
    p["fields"].append({"idx": 2, "tag": "input", "type": "text", "name": "x",
                        "label": "Favourite colour?", "required": True, "filled": False, "valueLen": 0})
    p["requiredUnfilled"] = [p["fields"][-1]]
    blocks, warns = adjudicate(p, Profile(), GateContext())
    assert any(b.startswith("required-unfilled") for b in blocks)
    assert any("favourite colour" in w for w in warns)


def test_confirmation_phrases():
    from app.portals.common import CONFIRM_RE
    assert CONFIRM_RE.search('Applied to "Senior Frontend Developer"')
    assert CONFIRM_RE.search("Your application was sent to Acme")
    assert not CONFIRM_RE.search("Apply now")
