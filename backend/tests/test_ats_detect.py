from app.portals.ats.detect import board_token, detect


def test_detect_and_token():
    assert detect("https://boards.greenhouse.io/acme/jobs/123") == "greenhouse"
    assert board_token("https://boards.greenhouse.io/acme/jobs/123", "greenhouse") == "acme"
    assert detect("https://jobs.lever.co/acme/uuid") == "lever"
    assert detect("https://jobs.ashbyhq.com/acme/uuid") == "ashby"
    assert detect("https://acme.wd5.myworkdayjobs.com/en-US/x") == "workday"
    assert board_token("https://acme.wd5.myworkdayjobs.com/en-US/x", "workday") == "acme"
    assert detect("https://careers.acme.com/apply/1") == "generic"
