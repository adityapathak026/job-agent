from app.core.identity import canon_url, role_key


def test_linkedin_variants_collapse():
    a = canon_url("https://www.linkedin.com/jobs/view/4012345678/?refId=abc&trackingId=x")
    b = canon_url("https://linkedin.com/jobs/search/?currentJobId=4012345678&keywords=react")
    c = canon_url("https://www.linkedin.com/jobs/view/senior-frontend-at-acme-4012345678")
    assert a == b == c == "linkedin:4012345678"


def test_portal_ids():
    assert canon_url("https://www.naukri.com/job-listings-react-dev-acme-270726506429") == "naukri:270726506429"
    assert canon_url("https://www.shine.com/jobs/react-developer/acme/19086961") == "shine:19086961"
    assert canon_url("https://in.indeed.com/viewjob?jk=abc123def456&from=serp") == "indeed:abc123def456"
    assert canon_url("https://wellfound.com/jobs/3012345-frontend-engineer") == "wellfound:3012345"
    assert canon_url("https://boards.greenhouse.io/acme/jobs/7654321?gh_src=x") == "greenhouse:7654321"
    assert canon_url("https://jobs.lever.co/acme/1B2C3D4E-5f6a-7b8c-9d0e-1f2a3b4c5d6e/apply") == \
        "lever:1b2c3d4e-5f6a-7b8c-9d0e-1f2a3b4c5d6e"
    assert canon_url("https://jobs.ashbyhq.com/acme/1b2c3d4e-5f6a-7b8c-9d0e-1f2a3b4c5d6e") == \
        "ashby:1b2c3d4e-5f6a-7b8c-9d0e-1f2a3b4c5d6e"
    assert canon_url("https://acme.wd5.myworkdayjobs.com/en-US/Careers/job/Mumbai/Frontend-Engineer_JR-10234") == \
        "workday:acme:JR-10234"


def test_generic_url_strips_tracking():
    assert canon_url("https://careers.acme.com/jobs/12?utm_source=li&dept=eng") == \
        "careers.acme.com/jobs/12?dept=eng"
    assert canon_url("") == ""


def test_role_key_collapses_seniority_and_suffixes():
    assert role_key("Acme Technologies Pvt Ltd", "Sr. Frontend Developer") == \
        role_key("Acme", "Frontend Engineer II")
    assert role_key("Acme", "Backend Engineer") != role_key("Acme", "Frontend Engineer")
