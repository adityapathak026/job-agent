from types import SimpleNamespace

from app.inbox.classify import _rule_bucket
from app.inbox.match import find_match


def test_rule_buckets():
    assert _rule_bucket("Update on your application", "we regret to inform you") == "rejection"
    assert _rule_bucket("Interview with Acme", "please share your availability") == "interview"
    assert _rule_bucket("Your offer letter", "pleased to offer you") == "offer"
    assert _rule_bucket("Next steps", "complete this HackerRank assessment") == "screening"
    assert _rule_bucket("Thanks!", "we have received your application") == "acknowledgement"
    assert _rule_bucket("Weekly digest", "10 new jobs for you") is None


def _app(i, company, title="Frontend Engineer"):
    return SimpleNamespace(id=i, posting=SimpleNamespace(company=company, title=title))


def test_match_by_domain_then_company_text_never_guesses():
    apps = [_app(1, "Cimpress India"), _app(2, "Flipkart")]
    ev = SimpleNamespace(application_id=None, sender="Talent <careers@cimpress.com>", subject="Hello", summary="")
    assert find_match(ev, apps).id == 1
    ev = SimpleNamespace(application_id=None, sender="no-reply@greenhouse.io", subject="Your Flipkart application", summary="")
    assert find_match(ev, apps).id == 2
    ev = SimpleNamespace(application_id=None, sender="hr@unknown.co", subject="Opportunity", summary="")
    assert find_match(ev, apps) is None
    ev = SimpleNamespace(application_id=2, sender="x@y.z", subject="", summary="")
    assert find_match(ev, apps).id == 2
