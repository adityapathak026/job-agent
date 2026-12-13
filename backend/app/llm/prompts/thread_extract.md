A candidate sent the e-mail below from their own mailbox. Decide whether it is part of a
job-application conversation with a recruiter or hiring manager (they applied, expressed
interest, sent a résumé, or replied to a job offer/description). If so, extract the company
and the job title as precisely as the text allows.

Return ONLY JSON:
{{"is_job_conversation": true|false, "company": "<name or empty>", "title": "<job title or empty>",
"recruiter_name": "<name or empty>", "confidence": <0-1>}}
Never invent a company or title that does not appear in the text.

To: {to}
Subject: {subject}

CANDIDATE'S E-MAIL
{body}

EARLIER MESSAGE IN THE THREAD (from the other side, may be empty)
{inbound}
