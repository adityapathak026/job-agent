Classify this email in the context of a job search. The candidate applied to the
companies listed. Decide which bucket it belongs to and which application it refers to.

BUCKETS
- rejection: not moving forward, position filled, other candidates
- interview: interview invite, schedule a call, technical round, availability request
- screening: shortlisted, recruiter screen, quick chat, assessment/HackerRank/Codility
- offer: offer letter, compensation discussion for an offer
- acknowledgement: "we received your application" — noise, no status change
- alert: portal job-alert digest / newsletter / promotional — noise
- unrelated: anything else

TRACKED APPLICATIONS (id | company | title)
{applications}

EMAIL
From: {sender}
Subject: {subject}
Body (truncated):
{body}

Return ONLY a JSON object:
{{"bucket": "<bucket>", "application_id": <id or null>, "confidence": <0-1>,
"needs_reply": <true if the candidate must respond, pick a slot, or send documents>,
"summary": "<one line>"}}
If you cannot match the mail to a tracked application with confidence >= 0.6, set
application_id to null. Never guess.
