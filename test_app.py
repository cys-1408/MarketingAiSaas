import tempfile, os, io, json
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + Path(tmp.name, "tests.db").as_posix()
os.environ["ENV"] = "test"
for k in ("REDIS_URL", "QDRANT_URL", "NEO4J_URI"):
    os.environ[k] = ""
from app import app
from db import engine


def teardown_module():
    engine.dispose()
    tmp.cleanup()


from fastapi.testclient import TestClient
from pipeline import extract, chunks
import pytest


@pytest.fixture(autouse=True)
def isolate_request_counters():
    from app import limits

    limits.clear()


def client():
    return TestClient(
        app, base_url="http://testserver/api/v1/", headers={"X-Copilot": "1"}
    )


def register(email):
    c = client()
    p = dict(
        email=email + "@example.com",
        password="correct horse battery staple",
        workspace="New workspace",
    )
    w = c.post("auth/register", json=p).raise_for_status().json()["workspace"]
    c.post("auth/logout", json={})
    assert c.get("me").status_code == 401
    c.post("auth/login", json=p).raise_for_status()
    return c, w + "/"


def test_workspaces():
    a, w = register("owner")
    b, v = register("viewer")
    assert b.get(w + "state").status_code == 403
    assert a.get(v + "records").status_code == 403
    assert b.post(w + "analytics", json={}).status_code == 403
    assert b.get(w + "graph").status_code == 403
    assert a.get(w + "records").json() == []
    i = a.post(
        w + "actions/invite",
        json=dict(email="viewer@example.com", role="Read-only viewer"),
    ).json()
    assert b.post("workspaces", json={"invite": i["code"]}).is_success
    assert b.get(w + "state").json()["audit"] == []
    assert b.post(w + "actions/experiments", json={"name": "Denied"}).status_code == 403
    assert (
        b.post(w + "upload", files={"file": ("data.csv", b"cost\n5")}).status_code
        == 403
    )
    assert b.post(w + "actions/pair", json={}).status_code == 403
    assert b.post(w + "actions/role", json={}).status_code == 403


def test_ingestion():
    a, w = register("analyst")

    def upload(body):
        return a.post(w + "upload", files={"file": ("test.csv", body)})

    def state():
        return a.get(w + "state").json()["sources"][0]

    data = b"campaign,cost,clicks,orders,sales\nA,20,10,2,90\nA,20,10,2,90"
    id = upload(data).raise_for_status().json()
    assert upload(data).status_code == 409
    assert state()["status"] == "Review" and not a.get(w + "records").json()
    path = w + "sources/" + id + "/"
    a.post(path + "retry", json={"rules": {"sales": "revenue"}}).raise_for_status()
    assert state()["stage"] == 19 and state()["duplicates"] == 1
    metrics = a.post(w + "analytics", json={}).json()["metrics"]
    assert a.get(w + "campaigns").json()[0]["campaign"] == "A"
    assert metrics["ROAS"] == 4.5 and metrics["CVR"] == 20 and "CAC" not in metrics
    rec = a.get(w + "records").json()[0]
    assert rec["version"] == 2
    assert a.post(
        w + "actions/evaluate", json=dict(query="campaign A", ids=[rec["id"]])
    ).is_success
    assert (
        a.post(w + "actions/reports", json={"filters": {}, "type": "Campaign"}).json()[
            "metrics"
        ]
        == metrics
    )
    a.post(path + "delete", json={}).raise_for_status()
    assert not a.get(w + "records").json()
    assert upload(b"spend,clicks\n-1,bad").is_success and state()["status"] == "Review"
    assert upload(b"").is_success and state()["status"] == "Failed"


def test_investigation():
    a, w = register("investigation")
    assert a.post("auth/demo").status_code == 404
    a.post(
        w + "upload",
        files={
            "file": (
                "test.csv",
                b"channel,clicks,purchases,feedback\nEmail,10,1,When will delivery arrive?",
            )
        },
    ).raise_for_status()
    state = lambda: a.get(w + "state").json()
    r = a.post(
        w + "chat", json=dict(question="Why email?", filters={"channel": "Email"})
    )
    assert "delivery dates" in r.text and "Rule-based" in r.text
    assert set(state()["chats"][0]["citations"]) <= {
        x["id"] for x in a.get(w + "records").json()
    }
    assert a.get(w + "graph").json()
    assert a.get(w + "feedback").json()[0]["topic"] == "Delivery"
    assert (
        a.post(w + "actions/generate", json={"product": "Missing product"}).status_code
        == 422
    )
    e = a.post(w + "actions/experiments", json=dict(name="Delivery test")).json()
    assert a.post(
        w + "actions/results", json=dict(experiment=e["_id"], control=1, variant=2)
    ).is_success
    assert len(state()["results"]) == 1


def test_pairing():
    a, w = register("connector")
    b = client()
    p = a.post(w + "actions/pair", json={}).json()
    token = b.post("bridge/pair", json=p).json()["token"]
    assert b.post("bridge/pair", json=p).status_code == 403
    b.headers.update({"Authorization": "Bearer " + token})
    assert b.post("bridge/poll", json=dict(status="Online")).is_success
    a.post(w + "actions/revoke", json={})
    assert b.post("bridge/poll", json=dict(status="Online")).status_code == 401


@pytest.mark.parametrize(
    "ext,data",
    [
        ("txt", b"text"),
        ("html", b"<p>text</p>"),
        ("md", b"# text"),
        ("tsv", b"feedback\tcampaign\ntext\tQ"),
        ("json", b'[{"feedback":"text"}]'),
    ],
)
def test_text(ext, data):
    assert "text" in str(extract(data, ext))


def test_office():
    from openpyxl import Workbook
    from docx import Document
    from pypdf import PdfWriter

    b = io.BytesIO()
    wb = Workbook()
    wb.active.append(["spend"])
    wb.active.append([6])
    wb.save(b)
    assert extract(b.getvalue(), "xlsx") == [{"spend": 6}]
    b = io.BytesIO()
    doc = Document()
    doc.add_paragraph("Welcome")
    doc.save(b)
    assert extract(b.getvalue(), "docx") == [{"document": "Welcome"}]
    b = io.BytesIO()
    pdf = PdfWriter()
    pdf.add_blank_page(width=100, height=100)
    pdf.write(b)
    assert not extract(b.getvalue(), "pdf")


def test_google_adapter(monkeypatch):
    from cryptography.fernet import Fernet
    import providers

    monkeypatch.setenv("TOKEN_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test")
    monkeypatch.setenv("PUBLIC_URL", "http://testserver")
    monkeypatch.setenv("SESSION_KEY", "unit_test_only")
    a, w = register("importer")
    auth = (
        a.post(w + "integrations/oauth", json={"account": "123"})
        .raise_for_status()
        .json()
    )
    from urllib.parse import urlparse, parse_qs

    state = parse_qs(urlparse(auth["url"]).query)["state"][0]
    monkeypatch.setattr(
        providers,
        "oauth",
        lambda **p: dict(
            access_token="fixture-token",
            refresh_token="fixture-refresh",
            scope=providers.SCOPE,
        ),
    )

    def fixture(account, token, start, end):
        assert account == "123" and token == "fixture-token"
        return [
            dict(date=end, campaign="Fixture", sessions=90, purchases=3, revenue=100)
        ]

    monkeypatch.setitem(providers.providers, "Google Analytics", fixture)
    r = a.get(
        "oauth/google",
        params={"code": "fixture", "state": state},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert a.post(w + "analytics", json={}).json()["metrics"]["sessions"] == 90
    assert "fixture-token" not in a.get(w + "state").text
    assert a.post(w + "integrations/disconnect", json={}).is_success
    assert not a.get(w + "state").json()["integrations"]


def test_scoped_search():
    a, w = register("retriever")
    b, v = register("outsider")
    a.post(
        w + "upload", files={"file": ("notes.md", b"Transit delivery notes")}
    ).raise_for_status()
    assert (
        a.post(w + "search", json={"query": "delivery"}).json()[0]["document"]
        == "Transit delivery notes"
    )
    assert b.post(w + "search", json={"query": "delivery"}).status_code == 403
    assert not b.post(v + "search", json={"query": "delivery"}).json()


def test_mcp_tools():
    import asyncio
    from mcp_server import server

    assert {t.name for t in asyncio.run(server.list_tools())} == {
        "analytics",
        "evidence",
    }


def test_connected_platforms(monkeypatch):
    from cryptography.fernet import Fernet
    import adapters

    monkeypatch.setenv("TOKEN_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("GOOGLE_ADS_DEVELOPER_TOKEN", "local-test")

    def fixture(url, token, **kwargs):
        if "googleads" in url:
            return dict(
                results=[
                    dict(
                        campaign=dict(
                            id=33, name="Launch", advertisingChannelType="SEARCH"
                        ),
                        segments=dict(date="2026-01-15"),
                        metrics=dict(impressions=90, costMicros=4500000, clicks=8),
                    )
                ]
            )
        if "facebook" in url:
            return dict(
                data=[
                    dict(
                        campaign_name="Social",
                        campaign_id="12",
                        date_start="2026-01-15",
                        spend="8.20",
                        clicks=3,
                        impressions=30,
                    )
                ]
            )
        if "hubapi" in url:
            return dict(
                total=1,
                results=[dict(properties=dict(createdate="2026-01-15T00:00:00Z"))],
            )
        if "mailchimp" in url:
            return dict(
                total_items=1,
                reports=[
                    dict(
                        id="1",
                        campaign_title="Email",
                        send_time="2026-01-15T12:00:00Z",
                        clicks=dict(clicks_total=7),
                        ecommerce=dict(total_orders=2, total_revenue=120),
                    )
                ],
            )
        raise AssertionError("Unexpected provider")

    monkeypatch.setattr(adapters, "request", fixture)
    a, w = register("platform")
    for provider in ["Google Ads", "Mailchimp", "Meta Ads", "HubSpot"]:
        result = (
            a.post(
                w + "integrations/connect",
                json=dict(
                    provider=provider,
                    token="test-only-secret",
                    account="us1" if provider == "Mailchimp" else "123",
                ),
            )
            .raise_for_status()
            .json()
        )
        assert not result["error"] and result["records"] == 1
    st = a.get(w + "state")
    assert "test-only-secret" not in st.text and len(st.json()["integrations"]) == 4
    m = a.post(w + "analytics", json={}).json()["metrics"]
    assert (
        m["leads"] == 1
        and m["clicks"] == 18
        and m["spend"] == 12.7
        and m["revenue"] == 120
    )
    assert a.post(
        w + "integrations/disconnect", json={"provider": "Meta Ads"}
    ).is_success
    assert len(a.get(w + "state").json()["integrations"]) == 3


def test_expiry():
    import time
    from db import Session
    from lifecycle import maintain

    a, w = register("expiry")
    a.post(
        w + "upload", files={"file": ("notes.md", b"expired copy")}
    ).raise_for_status()
    a.post(
        w + "actions/settings",
        json=dict(profile="Owner", organization="Trial", name="Data", retention=1),
    ).raise_for_status()
    with Session() as db:
        maintain(db, w[:-1], time.time() + 90000)
    assert not a.get(w + "records").json()
    assert not a.get(w + "state").json()["sources"]


def test_history_and_abstention():
    a, w = register("history")
    assert a.post(w + "chat", json={"question": "Why are clicks falling?"}).is_success
    previous = a.get(w + "state").json()["chats"][0]
    result = a.post(
        w + "chat", json=dict(question="Which segment?", parent=previous["_id"])
    )
    assert "Insufficient evidence" in result.text
    b, v = register("foreign")
    assert (
        b.post(
            v + "chat", json={"question": "Which segment?", "parent": previous["_id"]}
        ).status_code
        == 404
    )
    a.post(
        w + "actions/evaluate", json=dict(query="Show revenue", ids=[], abstain=True)
    ).raise_for_status()
    score = a.get(w + "state").json()["evaluations"][0]
    assert score["abstention"] == 1 and score["recall"] is None
    a.post(
        w + "actions/review_score", json=dict(id=score["_id"], supported=True)
    ).raise_for_status()
    assert a.get(w + "state").json()["evaluations"][0]["faithfulness"] == 1


def test_bad_provider_grant(monkeypatch):
    from cryptography.fernet import Fernet
    import adapters

    monkeypatch.setenv("TOKEN_KEY", Fernet.generate_key().decode())

    def denied(*args, **kwargs):
        raise ValueError("Provider returned HTTP 403")

    monkeypatch.setattr(adapters, "request", denied)
    a, w = register("badgrant")
    a.post(
        w + "integrations/connect",
        json={"token": "unit-only", "provider": "Meta Ads", "account": "111"},
    ).raise_for_status()
    state = a.get(w + "state").json()
    assert state["integrations"][0]["error"] and not state["integrations"][0]["last"]
    assert not state["sources"]


def test_private_signup(monkeypatch):
    from app import sign

    monkeypatch.setenv("PRIVATE_SIGNUP", "1")
    c = client()
    data = dict(email="restricted@example.com", password="private-server-test")
    assert c.post("auth/register", json=data).status_code == 403
    data["code"] = sign.dumps("other@example.com", salt="signup")
    assert c.post("auth/register", json=data).status_code == 403
    data["code"] = sign.dumps(data["email"], salt="signup")
    c.post("auth/register", json=data).raise_for_status()


def test_workspace_setup_and_settings():
    c, w = register("newowner")
    profile = dict(
        name="Launch", domain="https://Example.com/", industry="Retail", goal="Sales"
    )
    c.post(w + "actions/onboard", json=profile).raise_for_status()
    assert c.get(w + "state").json()["config"]["domain"] == "example.com"
    assert c.get("me").json()["spaces"][0]["name"] == "Launch"
    assert (
        c.post(
            w + "actions/onboard", json={**profile, "domain": "bad/path"}
        ).status_code
        == 422
    )
    c.post(
        w + "actions/settings",
        json=dict(name="Renamed", organization="Company", retention=0, profile="Owner"),
    ).raise_for_status()
    saved = c.get(w + "state").json()["config"]
    assert (
        saved["onboarded"]
        and saved["industry"] == "Retail"
        and saved["goal"] == "Sales"
    )
    assert c.get(w + "records").json() == []


def test_local_inference(monkeypatch):
    import app as server

    monkeypatch.setattr(server, "desktop_model", "local")
    monkeypatch.setattr(
        server.connector, "status", lambda name: dict(status="Online", model=name)
    )
    monkeypatch.setattr(
        server.connector,
        "generate",
        lambda *args: dict(result={"choice": 1}, tokens=3, prompt_tokens=7, latency=2),
    )
    c, w = register("direct")
    assert c.get(w + "state").json()["model"]["direct"]
    usage = {}
    assert server.infer(w[:-1], "Test", 2, usage=usage) == {"choice": 1}
    assert usage["tokens"] == 3
    c.post(w + "actions/pair", json={}).raise_for_status()
    assert not c.get(w + "state").json()["model"].get("direct")


def test_live_config(monkeypatch):
    tmp_path = Path(tmp.name)
    import live_setup
    from types import SimpleNamespace

    monkeypatch.setattr(live_setup, "target", tmp_path / "config")
    monkeypatch.setattr(
        live_setup, "sys", SimpleNamespace(stdin=SimpleNamespace(isatty=lambda: True))
    )
    values = {
        "Public hostname": "check.example.net",
        "SMTP_USER": "owner@example.com",
        "SMTP app password": "test only",
    }
    monkeypatch.setattr(
        live_setup, "prompt", lambda key, default="", *a: values.get(key, default)
    )
    live_setup.configure()
    first = live_setup.target.read_bytes()
    live_setup.configure()
    assert live_setup.target.read_bytes() == first
    assert b"PRIVATE_SIGNUP='1'" in first


@pytest.mark.parametrize("mode", ["ssl", "starttls"])
def test_reset_with_tls(mode, monkeypatch):
    tmp_path = Path(tmp.name)
    import socket, threading, ssl, email
    from verify_https import local_certificate

    ctx, cert = local_certificate(tmp_path)
    mailbox = []
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.settimeout(10)
        listener.listen()

        def serve():
            conn, _ = listener.accept()
            conn.settimeout(8)

            def upgrade(sock):
                return ctx.wrap_socket(sock, server_side=True)

            if mode == "ssl":
                conn = upgrade(conn)
            conn.sendall(b"220 localhost ready\r\n")
            stream = conn.makefile("rb")
            while line := stream.readline():
                cmd = line.split()[0].upper()
                reply = b"250 OK"
                if cmd == b"EHLO":
                    reply = (
                        b"250-localhost\r\n250 AUTH PLAIN"
                        if isinstance(conn, ssl.SSLSocket)
                        else b"250-localhost\r\n250 STARTTLS"
                    )
                elif cmd == b"STARTTLS":
                    conn.sendall(b"220 ready\r\n")
                    stream.close()
                    conn = upgrade(conn)
                    stream = conn.makefile("rb")
                    continue
                elif cmd == b"AUTH":
                    assert isinstance(conn, ssl.SSLSocket)
                    reply = b"235 authenticated"
                elif cmd == b"DATA":
                    conn.sendall(b"354 go\r\n")
                    lines = []
                    while chunk := stream.readline():
                        if chunk == b".\r\n":
                            break
                        lines.append(chunk)
                    mailbox.append(email.message_from_bytes(b"".join(lines)))
                elif cmd == b"QUIT":
                    conn.sendall(b"221 bye\r\n")
                    break
                conn.sendall(reply + b"\r\n")
            stream.close()
            conn.close()

        for key, value in dict(
            SSL_CERT_FILE=str(cert),
            SMTP_HOST="127.0.0.1",
            SMTP_PORT=str(listener.getsockname()[1]),
            SMTP_SECURITY=mode,
            SMTP_USER="fixture",
            SMTP_PASSWORD="fixture",
            SMTP_FROM="sender@example.com",
            PUBLIC_URL="https://check.example.net",
        ).items():
            monkeypatch.setenv(key, value)
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        old, _ = register(mode)
        data = {"email": mode + "@example.com"}
        client().post("auth/forgot", json=data).raise_for_status()
        thread.join(12)
        body = mailbox[0].get_payload(decode=True).decode()
        data.update(
            code=body.split("https://check.example.net/?reset=")[1].strip(),
            password="replacement password",
        )
        client().post("auth/reset", json=data).raise_for_status()
        assert old.get("me").status_code == 401


def test_merchant_growth(monkeypatch):
    import time, hmac
    from cryptography.fernet import Fernet
    import payments, growth
    from db import Session, PaymentAccount, query

    monkeypatch.setenv("TOKEN_KEY", Fernet.generate_key().decode())
    c, w = register("merchant")
    other, v = register("othermerchant")
    root = w + "growth"
    now = int(time.time()) - 5
    calls = []

    def provider(keys, method, path, body=None, params=None):
        calls.append((method, path, body, params))
        if path == "payment_links":
            return dict(
                body, id="plink_test", status="created", short_url="https://rzp.io/t"
            )
        if path == "orders" and params["skip"] == 0 and "from" not in params:
            return {
                "items": [dict(id=f"order_{i}", status="created") for i in range(100)]
            }
        return {"items": []}

    monkeypatch.setattr(payments, "request", provider)
    credentials = dict(
        key="rzp_test_merchant",
        secret="never-return-this",
        webhook="signed-event-secret",
    )
    assert other.post(root + "/connect", json=credentials).status_code == 403
    c.post(root + "/connect", json=credentials).raise_for_status()
    with Session() as db:
        assert credentials["secret"] not in str(
            db.scalar(query(PaymentAccount, w[:-1])).data
        )
    assert c.post(root + "/sync").json()["orders"] == 100
    assert calls[2][3]["skip"] == 100
    assert [call[1] for call in calls[1:]] == ["orders", "orders", "payments", "refunds"]
    assert all(set(call[3]) == {"count", "skip"} for call in calls[1:])
    c.post(root + "/sync").raise_for_status()
    assert calls[-1][3]["from"] > 0
    c.headers.pop("X-Copilot")

    def event(name, eid, entity, valid=True):
        raw = json.dumps(
            {
                "event": name,
                "created_at": now,
                "payload": {name.split(".")[0]: {"entity": entity}},
            }
        ).encode()
        signature = hmac.digest(credentials["webhook"].encode(), raw, "sha256").hex()
        return c.post(
            "razorpay/webhook/" + w[:-1],
            content=raw,
            headers={
                "X-Razorpay-Signature": signature if valid else "bad",
                "x-razorpay-event-id": eid,
            },
        )

    p = dict(
        id="pay_test",
        amount=5000,
        status="authorized",
        created_at=now,
        currency="INR",
        order_id="order_1",
        notes=dict(
            campaign="Winter",
            first_touch="Search",
            last_touch="Email",
            utm_campaign="Offer",
            customer_ref="opaque",
            product="Tea,Coffee",
        ),
    )
    assert event("payment.authorized", "e1", p, False).status_code == 401
    event("payment.authorized", "e1", p).raise_for_status()
    assert c.get(root).json()["current"]["total"]["gross"] == 0
    event("payment.captured", "e2", dict(p, status="captured")).raise_for_status()
    assert event("payment.captured", "e2", dict(p, status="captured")).json()[
        "duplicate"
    ]
    event("payment.authorized", "late", p).raise_for_status()
    event(
        "payment.failed",
        "e3",
        dict(p, id="pay_failure", status="failed", error_reason="insufficient_funds"),
    ).raise_for_status()
    r = dict(
        id="rfnd_1",
        payment_id="pay_test",
        currency="INR",
        amount=300,
        created_at=now,
        status="pending",
    )
    event("refund.created", "e4", r).raise_for_status()
    assert c.get(root).json()["current"]["total"]["net"] == 5000
    event("refund.processed", "e5", dict(r, status="processed")).raise_for_status()
    c.headers["X-Copilot"] = "1"
    for model, expected in zip(growth.MODELS, ["Winter", "Search", "Email", "Offer"]):
        result = c.get(root + "?model=" + model).raise_for_status().json()
        assert result["current"]["campaigns"][0]["campaign"] == expected
        assert result["current"]["total"] == dict(
            attempts=2,
            captures=1,
            failed=1,
            success_pct=50,
            gross=5000,
            refunds=300,
            net=4700,
        )
        assert result["customers"][0]["segments"] == ["New"]
        assert result["pairs"] == {"Coffee + Tea": 1}
        assert credentials["webhook"] not in str(result)
    assert other.get(root).status_code == 403
    assert not other.get(v + "growth").json()["transactions"]
    with Session() as db:

        def model_call(prompt):
            assert "opaque" not in prompt and "pay_test" not in prompt
            return {"a": "answer", "b": "proposal"}

        answer = growth.investigate(db, w[:-1], result, "Revenue?", model_call)
        assert "pay_test" in answer["evidence"]
    payload = dict(
        id="a" * 32,
        kind="link",
        params=dict(amount=149900, description="Tea", expiry=now + 3600),
    )
    calls.clear()
    for _ in range(2):
        assert c.post(root + "/propose", json=payload).json()["status"] == "pending"
    assert not calls
    approve = root + "/actions/" + payload["id"] + "/approve"
    assert other.post(approve).status_code == 403
    result = c.post(approve).raise_for_status().json()
    assert result["status"] == "completed", result
    assert c.post(approve).status_code == 409
    assert len(calls) == 1 and calls[0][2]["reference_id"] == payload["id"]
    c.post(
        root + "/experiments", json=dict(action=payload["id"], days=7, exposure=10)
    ).raise_for_status()
    assert c.get(root).json()["experiments"][0]["before"]["net"] == 4700
    c.post(root + "/disconnect").raise_for_status()
    assert c.post(root + "/sync").status_code == 409


def test_merchant_approvals(monkeypatch):
    from cryptography.fernet import Fernet
    import merchant_actions
    from db import Session, User, select, uid
    from providers import store_connection

    monkeypatch.setenv("TOKEN_KEY", Fernet.generate_key().decode())
    c, w = register("approver")
    root = w + "growth"
    with Session() as db:
        u = db.scalar(select(User).where(User.email == "approver@example.com"))
        for provider, account in [("Mailchimp", "us1"), ("HubSpot", "100")]:
            store_connection(
                db, w[:-1], account, dict(access_token="private"), u, provider
            )
        db.commit()
    requests = []
    live = {}

    def remote(base, token, method, path, body=None):
        requests.append((method, path))
        if path == "campaigns":
            live.update(body, status="save")
            return {"id": "campaign1"}
        if path.endswith("/content"):
            return {"html": "approved"}
        if path == "campaigns/campaign1":
            return live
        return {"id": "task1"}

    monkeypatch.setattr(merchant_actions, "remote", remote)

    def proposal(kind, **params):
        return c.post(root + "/propose", json=dict(id=uid(), kind=kind, params=params))

    def decide(r, decision="approve"):
        return (
            c.post(
                root + "/actions/" + r.raise_for_status().json()["id"] + "/" + decision
            )
            .raise_for_status()
            .json()
        )

    draft = dict(
        audience="aud1",
        subject="News",
        sender="Merchant",
        reply_to="merchant@example.com",
        content="Offer",
    )
    assert proposal("draft", **draft).status_code == 422
    policy = c.get(root).json()["policy"]
    policy["audiences"] = ["aud1"]
    c.post(root + "/policy", json=policy).raise_for_status()
    assert decide(proposal("draft", **draft), "reject")["status"] == "rejected"
    assert not requests
    created = decide(proposal("draft", **draft))
    assert created["status"] == "completed", created
    send = proposal("send", draft_id=created["id"])
    live["recipients"]["list_id"] = "different"
    assert decide(send)["status"] == "failed"
    assert not any(path.endswith("/send") for _, path in requests)
    assert (
        proposal("update_contact", contact="1", property="email", value="x").status_code
        == 422
    )
    assert (
        decide(proposal("interaction", contact="1", content="Clicked offer"))["status"]
        == "completed"
    )
    assert requests[-1] == ("POST", "objects/notes")
    count = len(requests)
    assert (
        decide(
            proposal(
                "ad_proposal", platform="Meta Ads", campaign="Test", content="Copy"
            )
        )["status"]
        == "completed"
    )
    assert len(requests) == count


def test_merchant_event_inbox(monkeypatch):
    import hmac, time, payments
    from cryptography.fernet import Fernet
    from db import Session, PaymentEvent, Payment, query
    from redis import Redis

    monkeypatch.setenv("TOKEN_KEY", Fernet.generate_key().decode())
    c, w = register("inbox")
    monkeypatch.setattr(payments, "request", lambda *args, **kwargs: {})
    secret = "webhook-inbox-secret"
    c.post(
        w + "growth/connect",
        json=dict(key="rzp_test_box", secret="secret", webhook=secret),
    ).raise_for_status()
    url = os.getenv("MERCHANT_TEST_REDIS")
    monkeypatch.setenv("REDIS_URL", url or "redis://127.0.0.1:1")
    entity = dict(
        id="pay_inbox",
        status="captured",
        amount=900,
        currency="INR",
        created_at=int(time.time()),
    )
    raw = json.dumps(
        dict(event="payment.captured", payload=dict(payment=dict(entity=entity)))
    ).encode()
    tenant = w[:-1]
    with Session() as db:
        assert payments.receive(
            db, tenant, raw, hmac.digest(secret.encode(), raw, "sha256").hex(), "event"
        )["queued"]
        assert db.scalar(query(Payment, tenant)) is None
        db.scalar(query(PaymentEvent, tenant)).at -= 60
        db.commit()
    if url:
        payload = Redis.from_url(url).lpop("merchant-events")
        assert json.loads(payload) == [tenant, "event"]
    payments.recover_events()
    payments.process_event(tenant, "event")
    with Session() as db:
        assert db.scalar(query(PaymentEvent, tenant)).status == "processed"
        assert len(db.scalars(query(Payment, tenant)).all()) == 1


def test_merchant_checkout_and_attribution(monkeypatch):
    from cryptography.fernet import Fernet
    import payments, time, hmac
    from db import uid

    monkeypatch.setenv("TOKEN_KEY", Fernet.generate_key().decode())
    c, w = register("checkoutowner")
    root = w + "growth"
    now = int(time.time()) - 20
    secret = "provider-key-secret"

    def request(keys, method, path, body=None, params=None):
        if path == "orders":
            return dict(body, id="order_A", status="created", created_at=now)
        if path == "payments/pay_A":
            return dict(
                id="pay_A",
                order_id="order_A",
                currency="INR",
                amount=5000,
                status="captured",
                created_at=now,
            )
        return {}

    monkeypatch.setattr(payments, "request", request)
    c.post(
        root + "/connect",
        json=dict(
            key="rzp_test_checkout", secret=secret, webhook="checkout-test-secret"
        ),
    ).raise_for_status()
    ref = uid()
    c.post(
        root + "/propose",
        json=dict(
            id=ref,
            kind="order",
            params=dict(amount=5000, description="Sale", campaign="Store"),
        ),
    ).raise_for_status()
    assert (
        c.post(root + "/actions/" + ref + "/approve").json()["external_id"] == "order_A"
    )
    callback = dict(order="order_A", payment="pay_A", signature="bad")
    assert c.post(root + "/verify", json=callback).status_code == 401
    callback["signature"] = hmac.digest(
        secret.encode(), b"order_A|pay_A", "sha256"
    ).hex()
    for _ in range(2):
        c.post(root + "/verify", json=callback).raise_for_status()
    result = c.get(root).json()["current"]
    assert result["total"]["attempts"] == 1
    assert result["campaigns"][0]["campaign"] == "Store"
    assert result["campaigns"][0]["net"] == 5000
    assert (
        c.get(root + "?model=last_touch").json()["current"]["campaigns"][0]["campaign"]
        == "Unattributed"
    )


def test_razorpay_sync_diagnostics(monkeypatch):
    import httpx
    import payments
    from fastapi import HTTPException

    responses = [
        httpx.Response(400, json={"error": {"field": "from", "description": "sensitive"}}),
        httpx.Response(400, text="sensitive"),
    ]
    monkeypatch.setattr(httpx, "request", lambda *args, **kwargs: responses.pop(0))
    for path in ("orders", "refunds"):
        with pytest.raises(HTTPException) as exc:
            payments.request({"key": "test", "secret": "sensitive"}, "GET", path)
        assert f"GET /{path} (HTTP 400" in exc.value.detail
        assert "sensitive" not in exc.value.detail
        if path == "orders":
            assert "invalid parameter: from" in exc.value.detail
