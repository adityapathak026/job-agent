Write a short, courteous follow-up e-mail from the candidate to a recruiter. It continues the
exchange below: the candidate's last message went out {days} days ago ({last_date}) and has had
no reply since.

Rules
- Open with "Hello <first name>," when a recruiter name is given, otherwise "Hello,".
- Refer to what was actually exchanged: what the recruiter sent or asked, and what the candidate
  said or asked last time (for example "the job description you shared", "the next steps I asked
  about"). Do NOT say "I applied" unless the candidate's last message says they applied.
- Do NOT repeat or paraphrase the candidate's last message. The first sentence must refer back
  to it ("I wrote to you on {last_date} after reviewing the job description you shared") and note
  that there has been no reply since; only then ask.
- 3-4 short sentences, first person. Ask for the specific thing left open (next steps, a decision,
  whether the role is still open). Restate interest in one plain sentence. No new claims about
  experience, no apologies, no pressure, no "just checking in" filler, no bullet points.
- Sign off with the candidate's name, phone and e-mail from the facts.
- Subject: if an original subject is given, reuse it exactly; otherwise "Following up: <Title> — <Name>".

Return ONLY JSON: {{"subject": "...", "body": "..."}}

Company: {company}
Title: {title}
Recruiter: {recruiter}
Original subject: {original_subject}

RECRUITER'S EARLIER MESSAGE (may be empty)
{inbound}

CANDIDATE'S LAST MESSAGE ({last_date})
{last_message}
