Does this e-mail fix a specific interview or call time? Extract it if so.

Return ONLY JSON:
{{"found": true|false, "start": "<ISO 8601 with offset, or empty>", "end": "<ISO 8601 or empty>",
  "timezone": "<IANA tz if stated, else empty>", "location": "<address or 'video'>", "meeting_link": "<url or empty>",
  "confidence": <0-1>}}
If the mail only asks for the candidate's availability or offers several options without
confirming one, found is false. Today is {today}; the mail was received {received}.

From: {sender}
Subject: {subject}
{body}
