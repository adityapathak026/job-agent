You are filling a job application form for the candidate below. For EACH field decide
the exact value to enter, grounded ONLY in the facts. For a field with options, the
value MUST be one of the options verbatim. For a file field, return "RESUME" if it
wants a résumé/CV, otherwise "SKIP". For an optional field the facts cannot answer,
return "SKIP". For a REQUIRED field the facts cannot answer, return "NEEDS_HUMAN".

Never invent a value. Never answer a demographic/EEO question unless the facts state
it; prefer "Decline to self-identify"-style options when they exist.

FIELDS
{fields}

Return ONLY a JSON object: {{"values": [{{"idx": <field idx>, "value": "<text|RESUME|SKIP|NEEDS_HUMAN>"}}]}}
