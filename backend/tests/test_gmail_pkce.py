from urllib.parse import parse_qs, urlsplit

from app.inbox import gmail_oauth


def test_consent_url_carries_pkce_challenge_and_verifier_is_returned(monkeypatch):
    monkeypatch.setattr(gmail_oauth.settings, "google_client_id", "id.apps.googleusercontent.com")
    monkeypatch.setattr(gmail_oauth.settings, "google_client_secret", "secret")
    url, verifier = gmail_oauth.auth_url("st", gmail_oauth.scopes_for(True))
    q = parse_qs(urlsplit(url).query)
    assert verifier and len(verifier) >= 43
    assert q["code_challenge_method"] == ["S256"] and q["code_challenge"]
    assert "gmail.send" in q["scope"][0] and "gmail.readonly" in q["scope"][0]


def test_exchange_flow_reuses_the_given_verifier(monkeypatch):
    monkeypatch.setattr(gmail_oauth.settings, "google_client_id", "id.apps.googleusercontent.com")
    monkeypatch.setattr(gmail_oauth.settings, "google_client_secret", "secret")
    flow = gmail_oauth._flow("st", gmail_oauth.SCOPES, "my-verifier-value-that-is-long-enough-for-pkce-123")
    assert flow.code_verifier == "my-verifier-value-that-is-long-enough-for-pkce-123"
