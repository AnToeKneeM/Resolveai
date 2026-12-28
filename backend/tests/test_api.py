import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.config import Settings
from app.db.models import Account, AccountStatus
from app.main import create_app


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/api/session"), ("GET", "/api/tools"), ("GET", "/api/audit"),
     ("GET", "/api/overview"),
     ("POST", "/api/tools/get_account")],
)
def test_sign_in_is_required(sign_in, method, path):
    body = {"json": {}} if method == "POST" else {}
    assert sign_in().request(method, path, **body).status_code == 401


def test_sign_in_and_out(sign_in):
    client = sign_in("maya.chen")
    assert client.get("/api/session").json()["name"] == "Maya Chen"
    client.delete("/api/session")
    assert client.get("/api/session").status_code == 401


@pytest.mark.parametrize("username", ["tom.reyes", "nobody"])
def test_disabled_and_unknown_people_cannot_sign_in(sign_in, username):
    response = sign_in().post("/api/session", json={"username": username})
    assert response.status_code == 401


def test_disabling_an_account_ends_its_session(sign_in, seeded):
    client = sign_in("eric.lund")
    account = seeded.scalars(select(Account).filter_by(username="eric.lund")).one()
    account.status = AccountStatus.DISABLED
    seeded.commit()
    assert client.get("/api/session").status_code == 401


def test_tampered_cookie_is_rejected(sign_in):
    client = sign_in("maya.chen")
    cookie = client.cookies["session"]
    client.cookies.clear()
    client.cookies.set("session", "x" + cookie[1:])
    assert client.get("/api/session").status_code == 401


def test_tool_call_uses_the_signed_in_person(sign_in):
    client = sign_in("maya.chen")
    assert client.post("/api/tools/get_account", json={}).json()["data"]["name"] == "Maya Chen"
    denied = client.post("/api/tools/get_account", json={"username": "victor.hale"})
    assert denied.status_code == 403
    assert denied.json()["decision"] == "denied"


def test_tool_list_has_schemas_and_no_approval_tool(sign_in):
    tools = {t["name"]: t for t in sign_in("maya.chen").get("/api/tools").json()}
    assert "reason" in tools["request_account_unlock"]["input_schema"]["properties"]
    assert not any("approve" in name for name in tools)


def test_only_technicians_read_the_audit_log(sign_in):
    maya = sign_in("maya.chen")
    maya.post("/api/tools/get_account", json={"username": "victor.hale"})
    assert maya.get("/api/audit").status_code == 403
    newest = sign_in("sam.okafor").get("/api/audit").json()[0]
    assert (newest["actor"], newest["decision"]) == ("Maya Chen", "denied")


def test_startup_without_seed_data_explains_the_fix(tmp_path):
    url = f"sqlite:///{(tmp_path / 'empty.db').as_posix()}"
    app = create_app(Settings(_env_file=None, database_url=url))
    with pytest.raises(RuntimeError, match="app.db.seed"), TestClient(app):
        pass
    app.state.session_factory.kw["bind"].dispose()


def test_weak_session_secret_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, session_secret="")


def test_chat_acts_as_the_signed_in_person_and_remembers(sign_in):
    maya = sign_in("maya.chen")
    first = maya.post("/api/chat", json={"message": "I'm locked out"}).json()
    assert first["outcome"] == "answered"
    assert first["actions"][-1]["decision"] == "needs_approval"
    second = maya.post("/api/chat", json={
        "message": "Show my tickets", "conversation_id": first["conversation_id"]}).json()
    assert second["conversation_id"] == first["conversation_id"]


def test_chat_history_is_private(sign_in):
    chat = sign_in("maya.chen").post("/api/chat", json={"message": "Hi there"}).json()
    # Not even a technician can continue someone else's chat.
    response = sign_in("sam.okafor").post(
        "/api/chat", json={"message": "Hi", "conversation_id": chat["conversation_id"]})
    assert response.status_code == 404


def test_chat_requires_sign_in_and_text(sign_in):
    assert sign_in().post("/api/chat", json={"message": "Hi"}).status_code == 401
    assert sign_in("maya.chen").post("/api/chat", json={"message": ""}).status_code == 422


@pytest.mark.parametrize("path", ["/api/session", "/api/chat", "/api/tools/{name}"])
def test_examples_prefilled_in_docs_work(sign_in, path):
    """People click Execute without editing, so the suggested body must succeed."""
    client = sign_in("victor.hale")
    api = client.get("/openapi.json").json()
    schema = api["paths"][path]["post"]["requestBody"]["content"]["application/json"]["schema"]
    if "$ref" in schema:
        schema = api["components"]["schemas"][schema["$ref"].split("/")[-1]]
    if "examples" in schema:
        example = schema["examples"][0]
    else:
        example = {name: p["examples"][0] for name, p in schema["properties"].items()}
    response = client.post(path.format(name="get_account"), json=example)
    assert response.status_code == 200, response.text


def test_built_website_is_served_without_hiding_the_api(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<title>ResolveAI</title>")
    monkeypatch.setattr("app.main.FRONTEND", tmp_path)
    client = TestClient(create_app(Settings(_env_file=None)), base_url="http://localhost")
    assert "ResolveAI" in client.get("/").text
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/docs").status_code == 200
    assert client.get("/api/nothing").status_code == 404


def test_overview_shows_only_the_signed_in_person(sign_in):
    data = sign_in("lucia.romano").get("/api/overview?username=victor.hale").json()
    assert data["account"]["username"] == "lucia.romano"
    assert data["devices"][0]["disk_free_gb"] == 3
    assert {s["name"]: s["state"] for s in data["services"]}["Printing"] == "outage"
