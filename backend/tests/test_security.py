from app.db.models import Conversation
from app.security import MAX_BODY_BYTES, RateLimiter


def test_unknown_host_names_are_refused(sign_in):
    response = sign_in().get("/api/health", headers={"Host": "evil.example"})
    assert response.status_code == 400


def test_security_headers(sign_in):
    client = sign_in()
    headers = client.get("/api/health").headers
    assert "default-src 'self'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["cache-control"] == "no-store"
    assert "content-security-policy" not in client.get("/docs").headers


def test_oversized_requests_are_refused(sign_in):
    client = sign_in("maya.chen")
    big = "x" * (MAX_BODY_BYTES + 1)
    assert client.post("/api/tools/get_account", json={"username": big}).status_code == 413

    def chunks():  # sent without a Content-Length header
        yield b'{"username": "'
        yield big.encode()
        yield b'"}'

    response = client.post("/api/tools/get_account", content=chunks(),
                           headers={"Content-Type": "application/json"})
    assert response.status_code == 413


def test_cross_site_form_posts_are_refused(sign_in):
    """A web form can only send simple content types, and those are not accepted."""
    client = sign_in("maya.chen")
    for content_type in ("text/plain", "application/x-www-form-urlencoded"):
        response = client.post("/api/tools/get_account", content=b"{}",
                               headers={"Content-Type": content_type})
        assert response.status_code == 422


def test_session_cookie_flags(sign_in):
    cookie = sign_in().post(
        "/api/session", json={"username": "maya.chen"}).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_chat_is_rate_limited_per_person(sign_in):
    maya = sign_in("maya.chen")
    codes = [maya.post("/api/chat", json={"message": "zebra"}).status_code for _ in range(21)]
    assert codes == [200] * 20 + [429]
    assert sign_in("eric.lund").post("/api/chat", json={"message": "zebra"}).status_code == 200


def test_rate_limit_resets_after_a_minute():
    now = [0.0]
    limiter = RateLimiter(2, clock=lambda: now[0])
    assert [limiter.allow(1) for _ in range(3)] == [True, True, False]
    now[0] = 60
    assert limiter.allow(1)


def test_very_long_chats_are_stopped(sign_in, seeded):
    maya = sign_in("maya.chen")
    chat_id = maya.post("/api/chat", json={"message": "zebra"}).json()["conversation_id"]
    chat = seeded.get(Conversation, chat_id)
    chat.messages = chat.messages * 50
    seeded.commit()
    response = maya.post("/api/chat", json={"message": "zebra", "conversation_id": chat_id})
    assert response.status_code == 409
