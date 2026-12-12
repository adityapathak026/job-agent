Answer this screening question using ONLY the facts.

Question: {q}
{options_line}
Rules:
- Match the format the question asks for. A number -> just the number (e.g. "20").
  Yes/no -> "Yes" or "No". Short text -> one line. If options are listed, the answer
  MUST be exactly one of the options.
- Convert units when the facts allow it (e.g. notice period in days -> weeks or months;
  LPA -> annual amount in the same currency) and say nothing else.
- If the facts do not contain what is needed, return exactly: NEEDS_HUMAN
- Never guess a salary, date, rating, year count or preference that is not in the facts.

Return ONLY a JSON object: {{"answer": "<answer or NEEDS_HUMAN>", "fact_used": "<which fact, or empty>"}}
