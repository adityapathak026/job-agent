Extract a structured candidate profile from this résumé text. Use ONLY what the text
states; leave a field empty/null if it is not there. Do not infer salary, notice
period or preferences — those are asked separately.

RÉSUMÉ TEXT
{text}

Return ONLY a JSON object with this shape:
{{"identity": {{"full_name": "", "email": "", "phone": "", "location": "", "linkedin": null, "portfolio": null, "github": null}},
"employment": {{"current_company": null, "current_title": null, "total_experience_years": 0}},
"education": {{"degree": "", "field": "", "university": "", "graduation_year": null}},
"skills": {{"core": [], "secondary": [], "domain": []}},
"pitch": {{"headline": "", "highlights": []}},
"suggested_target_roles": []}}
