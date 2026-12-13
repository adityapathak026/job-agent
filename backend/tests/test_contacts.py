from app.core.contacts import extract_emails


def test_picks_recruiter_addresses_and_dedupes():
    txt = ("Interested? Send your CV to Priya.Sharma@acme-corp.in or hr@acme-corp.in. "
           "Again: priya.sharma@acme-corp.in.")
    assert extract_emails(txt) == ["priya.sharma@acme-corp.in", "hr@acme-corp.in"]


def test_drops_portal_noreply_and_image_names():
    txt = ("jobs-noreply@linkedin.com noreply@naukri.com logo@2x.png careers@greenhouse.io "
           "support@acme.com talent@acme.com")
    assert extract_emails(txt) == ["talent@acme.com"]


def test_empty_and_none_safe():
    assert extract_emails("") == []
    assert extract_emails(None) == []
