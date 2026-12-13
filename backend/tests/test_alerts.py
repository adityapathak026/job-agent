from app.inbox.alerts import extract_jobs, unwrap


def test_extracts_portal_jobs_dedupes_and_cleans_urls():
    links = [
        ("https://www.linkedin.com/comm/jobs/view/4123456789/?trackingId=abc&refId=x", "Senior Frontend Engineer"),
        ("https://www.linkedin.com/comm/jobs/view/4123456789/?trackingId=def", "View job"),
        ("https://www.naukri.com/job-listings-react-developer-acme-mumbai-3-to-6-years-131225500123?src=jobsearchDesk", "React Developer"),
        ("https://in.indeed.com/rc/clk?jk=0123456789abcdef&from=ja", "Frontend Developer - Acme"),
        ("https://www.linkedin.com/comm/jobs/search/?keywords=react", "See all jobs"),
        ("https://www.linkedin.com/psettings/email-unsubscribe", "Unsubscribe"),
        ("https://t.example-tracker.com/c?url=https%3A%2F%2Fwww.shine.com%2Fjobs%2Ffrontend-developer%2Facme%2F1234567", "Frontend Developer"),
    ]
    jobs = extract_jobs(links, "LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>", "5 new jobs for Frontend Developer")
    assert [j.source for j in jobs] == ["linkedin", "naukri", "indeed", "shine"]
    assert jobs[0].url == "https://www.linkedin.com/jobs/view/4123456789/" and jobs[0].title == "Senior Frontend Engineer"
    assert jobs[0].easy_apply is True and jobs[0].external_id == "4123456789"
    assert jobs[1].url.startswith("https://www.naukri.com/job-listings-react-developer") and "?" not in jobs[1].url
    assert jobs[2].url == "https://www.indeed.com/viewjob?jk=0123456789abcdef"
    assert jobs[3].url == "https://www.shine.com/jobs/frontend-developer/acme/1234567"


def test_unwrap_only_follows_http_targets():
    assert unwrap("https://x.com/r?u=https%3A%2F%2Fy.com%2Fjob%2F1") == "https://y.com/job/1"
    assert unwrap("https://x.com/r?u=not-a-url") == "https://x.com/r?u=not-a-url"


def test_page_title_parsing():
    from app.inbox.alerts import title_company_from_page_title as f
    assert f("linkedin", "Acme Corp hiring Senior Frontend Engineer in Mumbai, Maharashtra, India | LinkedIn") == ("Senior Frontend Engineer", "Acme Corp")
    assert f("naukri", "React Developer - Beta Labs - Pune | Naukri.com") == ("React Developer", "Beta Labs")
    assert f("shine", "UI Developer") == ("UI Developer", "")


def test_path_encoded_redirects_and_other_boards_are_mined():
    from app.inbox.alerts import extract_jobs, unwrap
    tracked = "https://postoffice.hirist.com/CL0/https:%2F%2Fwww.hirist.com%2Fj%2Fappsforbharat-frontend-engineer-reactnext-js-1688329%3Fref=ep_ev_ml%26utm_source=em/1/0100019b"
    assert unwrap(tracked).startswith("https://www.hirist.com/j/appsforbharat-frontend-engineer-reactnext-js-1688329")
    jobs = extract_jobs([(tracked, "Frontend Engineer Firstprinciple AppsforBharat"),
                         ("https://postoffice.hirist.com/CL0/https:%2F%2Fwww.hirist.com%2Fjobfeed%2F%3Fref=x/1/0", "See All Matching Jobs →"),
                         ("https://www.instahyre.com/job-123456/frontend-engineer-at-acme/", "Frontend Engineer at Acme")],
                        "hirist <info@hirist.com>", "10+ Jobs Matching Your Profile")
    assert [j.source for j in jobs] == ["hirist", "instahyre"]
    assert jobs[0].external_id == "1688329" and jobs[0].url == "https://www.hirist.com/j/appsforbharat-frontend-engineer-reactnext-js-1688329"
    assert jobs[1].external_id == "123456"
