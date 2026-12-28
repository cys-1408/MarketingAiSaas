import secrets, hashlib, json, asyncio, math, logging
import mailer, connector, re
from fastapi.responses import JSONResponse
from collections import defaultdict, deque
from fastapi import (
    FastAPI,
    Request,
    HTTPException,
    Response,
    Depends,
    BackgroundTasks,
    UploadFile,
    APIRouter,
)
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from itsdangerous import URLSafeTimedSerializer
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from prometheus_fastapi_instrumentator import Instrumentator
from db import *
import catalog
from sqlalchemy.orm import defer
from sqlalchemy.exc import IntegrityError

from pipeline import run, STAGES, FIELDS, FORMATS
from search import investigate, metrics, grouped, retrieve, scope
from pathlib import Path

prod = os.getenv("ENV") == "production"
secret = (
    os.environ["SESSION_KEY"]
    if prod
    else os.getenv("SESSION_KEY") or secrets.token_hex(32)
)
sign = URLSafeTimedSerializer(secret)
password = PasswordHasher()
app = FastAPI(title="Marketing Intelligence & Campaign Copilot")
api = APIRouter(prefix="/api/v1")
if prod and len(secret) < 32:
    raise RuntimeError("Configure SESSION_KEY")
if not prod:
    Base.metadata.create_all(engine)
if os.getenv("METRICS"):
    Instrumentator().instrument(app).expose(app)
limits = defaultdict(deque)
from redis.asyncio import Redis as AsyncRedis

limiter = (
    AsyncRedis.from_url(os.environ["REDIS_URL"], socket_timeout=3)
    if os.getenv("REDIS_URL")
    else None
)


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    from fastapi.responses import JSONResponse

    return JSONResponse(
        status_code=409,
        content={"detail": "This record already exists or changed. Refresh and retry."},
    )


@app.middleware("http")
async def control(r: Request, call):
    if r.method != "GET":
        if r.headers.get("sec-fetch-site") == "cross-site" or (
            not r.url.path.startswith(("/api/v1/bridge/", "/api/v1/razorpay/webhook/"))
            and r.headers.get("x-copilot") != "1"
        ):
            return Response(status_code=403)
        if int(r.headers.get("content-length", 0)) > 10500000:
            return Response(status_code=413)
        if limiter and not r.url.path.startswith("/api/v1/bridge/poll"):
            auth_path = r.url.path.startswith(("/api/v1/auth/", "/api/v1/bridge/pair"))
            limit = 18 if auth_path else 120
            key = f"limits:{r.client.host}:{auth_path}:{int(time.time() // 60)}"
            try:
                pipe = limiter.pipeline()
                count, _ = await pipe.incr(key).expire(key, 70).execute()
            except Exception:
                return Response(status_code=503)
            if count > limit:
                return Response(status_code=429, headers={"Retry-After": "60"})
        elif "/bridge/" not in r.url.path:
            q = limits[r.client.host]
            now = time.time()
            while q and q[0] < now - 60:
                q.popleft()
            if len(q) >= 90:
                return Response(status_code=429)
            q.append(now)
    res = await call(r)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["X-Frame-Options"] = "DENY"
    res.headers["Referrer-Policy"] = "no-referrer"
    if not r.url.path.startswith(("/docs", "/redoc")):
        res.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        )
    res.headers["Cache-Control"] = "no-store"
    logging.getLogger("uvicorn.error").info(
        json.dumps(dict(method=r.method, path=r.url.path, status=res.status_code))
    )
    return res


def session():
    with Session() as db:
        yield db


DB = Depends(session)


def check(condition, msg="Access denied", code=403):
    if not condition:
        raise HTTPException(code, msg)


def decode(v, salt="auth", age=86400):
    try:
        return sign.loads(v, salt=salt, max_age=age)
    except Exception:
        raise HTTPException(401, "Expired or invalid session")


def current(r: Request, db=DB):
    id, rev = decode(r.cookies.get("session", ""))
    u = db.get(User, id)
    check(u and rev == u.revision, "Sign in again", 401)
    return u


USER = Depends(current)
roles = [
    "Owner",
    "Administrator",
    "Analyst",
    "Marketer",
    "Reviewer",
    "Read-only viewer",
]


def role(db, w, u, allowed=roles):
    m = db.scalar(query(Member, w).where(Member.user == u.id))
    check(m and m.role in allowed)
    return m.role


def audit(db, w, u, event):
    add(db, Audit, w, actor=u.email, event=event)
    db.commit()


def workspace(db, u, name):
    check(isinstance(name, str) and name.strip(), "Workspace name required", 422)
    x = Workspace(name=name[:80])
    db.add(x)
    db.flush()
    db.add(Member(w=x.id, user=u.id, role="Owner"))
    audit(db, x.id, u, "Created workspace")

    return x.id


class Login(BaseModel):
    email: EmailStr | None = None
    password: str = Field(default="", max_length=256)
    name: str = ""
    workspace: str = "My workspace"
    code: str = ""


@api.post("/auth/{action}")
def auth(
    request: Request,
    action: str,
    res: Response,
    bg: BackgroundTasks,
    p: Login | None = None,
    db=DB,
):
    if action == "logout":
        if request.cookies.get("session"):
            try:
                user = current(request, db)
                user.revision += 1
                db.commit()
            except HTTPException:
                pass
        res.delete_cookie("session")
        return {}
    check(action in {"register", "login", "forgot", "reset"}, "Unsupported action", 404)
    check(p and p.email, "Credentials required", 422)
    email = str(p.email).lower()
    u = db.scalar(select(User).where(User.email == email))
    if action == "forgot":
        try:
            mailer.settings(os.environ)
        except ValueError:
            raise HTTPException(
                503, "Complete SMTP and public HTTPS configuration first"
            )
        if u:
            bg.add_task(
                mailer.send_reset, email, sign.dumps([u.id, u.revision], salt="reset")
            )
        return {"message": "Check your inbox if registered."}
    check(len(p.password) >= 10, "Use at least 10 characters", 422)
    w = None
    if action == "register":
        if os.getenv("PRIVATE_SIGNUP") == "1":
            try:
                allowed = sign.loads(p.code, salt="signup", max_age=86400)
            except Exception:
                allowed = None
            check(
                allowed == email,
                "A valid registration code for this email is required",
                403,
            )
        check(not u, "Email already in use", 409)
        u = User(
            email=email,
            password=password.hash(p.password),
            name=(p.name or email.split("@")[0])[:80],
        )
        db.add(u)
        db.flush()
        w = workspace(db, u, p.workspace)
    elif action == "reset":
        check(u and decode(p.code, "reset", 1800) == [u.id, u.revision])
        u.revision += 1
        u.password = password.hash(p.password)
        db.commit()
    else:
        check(action == "login" and u, "Invalid credentials", 401)
        try:
            password.verify(u.password, p.password)
        except VerificationError:
            raise HTTPException(401, "Invalid credentials")
    res.set_cookie(
        "session",
        sign.dumps([u.id, u.revision], salt="auth"),
        httponly=True,
        secure=prod,
        samesite="lax",
        max_age=86400,
    )
    return {"workspace": w}


@api.get("/signup-policy")
def signup_policy():
    return {"private": os.getenv("PRIVATE_SIGNUP") == "1"}


@api.get("/me")
def me(u=USER, db=DB):
    return dict(
        name=u.name,
        email=u.email,
        roles=roles,
        spaces=[
            dict(id=x.id, name=x.name, demo=x.demo, role=m.role)
            for x, m in db.execute(
                select(Workspace, Member).join(Member).where(Member.user == u.id)
            )
        ],
        fields=FIELDS,
        stages=STAGES,
    )


@api.post("/workspaces")
def create(p: dict, u=USER, db=DB):
    if p.get("invite"):
        w, id = decode(p["invite"], "invite", 604800)
        i = get(db, Invite, w, id)
        check(
            i
            and i.data["email"] == u.email
            and not db.scalar(query(Member, w).where(Member.user == u.id))
        )
        db.add(Member(w=w, user=u.id, role=i.data["role"]))
        db.delete(i)
        audit(db, w, u, "Joined workspace")
        return w
    return workspace(db, u, p.get("name", ""))


def pack(x):
    return dict(**x.data, _id=x.id, _at=x.at)


desktop_model = os.getenv("COPILOT_LOCAL_MODEL") if not prod else None


if desktop_model:

    @api.get("/desktop/status")
    def desktop_status():
        return {"model": desktop_model}


def health(c):
    if desktop_model and not c:
        return {**connector.status(desktop_model), "direct": True, "seen": time.time()}
    return (
        {
            **c.data,
            "seen": c.seen,
            "status": c.data.get("status") if time.time() - c.seen < 20 else "Offline",
        }
        if c
        else {"status": "Unpaired"}
    )


def source(s):
    return dict(
        **pack(s),
        name=s.name,
        status=s.status,
        version=s.version,
        stage=s.stage,
        error=s.error,
    )


def record(a):
    return {
        **{k: v for k, v in a.data.items() if k != "_tokens"},
        "id": a.id,
        "source": a.source,
        "line": a.line,
        "version": a.version,
    }


collections = dict(
    experiments=Experiment,
    results=Result,
    drafts=Draft,
    chats=Chat,
    evaluations=Evaluation,
    reports=Report,
    syncs=Sync,
)


@api.get("/{w}/state")
def state(w: str, u=USER, db=DB):
    admin = role(db, w, u) in roles[:2]
    return dict(
        config=db.get(Workspace, w).config,
        googleOAuth=configured(),
        sources=list(
            map(
                source,
                db.scalars(
                    query(Source, w)
                    .options(defer(Source.raw))
                    .order_by(Source.at.desc())
                ),
            )
        ),
        scheduled=bool(os.getenv("REDIS_URL")),
        model=health(db.scalar(query(Connector, w))),
        integrations=list(map(pack, rows(db, Integration, w))),
        team=[
            dict(name=a.name, email=a.email, id=m.id, role=m.role)
            for a, m in db.execute(
                select(User, Member).join(Member).where(Member.w == w)
            )
        ]
        if admin
        else [],
        audit=[pack(a) for a in rows(db, Audit, w, 250)] if admin else [],
        **{k: [pack(a) for a in rows(db, t, w, 100)] for k, t in collections.items()},
    )


@api.get("/{w}/records")
def records(w: str, offset: int = 0, limit: int = 2000, u=USER, db=DB):
    role(db, w, u)
    check(offset >= 0 and 1 <= limit <= 2000, "Invalid page", 422)
    return JSONResponse(
        [
            record(a)
            for a in db.scalars(
                query(Record, w)
                .options(defer(Record.vector), defer(Record.text))
                .join(Source)
                .where(
                    Source.w == w,
                    Source.status == "Ready",
                    Source.version == Record.version,
                )
                .order_by(Record.id)
                .offset(offset)
                .limit(limit)
            )
        ]
    )


@api.get("/{w}/graph")
def links(w: str, u=USER, db=DB):
    role(db, w, u)
    return JSONResponse(
        [
            tuple(a)
            for a in db.execute(
                select(Link.left, Link.right, Link.kind, Link.record)
                .where(Link.w == w)
                .join(Record, Record.id == Link.record)
                .join(Source, Source.id == Link.source)
                .where(
                    Record.w == w,
                    Source.w == w,
                    Source.status == "Ready",
                    Source.version == Record.version,
                )
            )
        ]
    )


class EvidenceQuery(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    campaign: str = ""


@api.post("/{w}/search")
def search_records(w: str, p: EvidenceQuery, u=USER, db=DB):
    role(db, w, u)
    return [
        record(r)
        for r in retrieve(w, scope(visible(db, w), p.model_dump()), p.query)[:5]
    ]


@api.get("/{w}/campaigns")
def campaigns(w: str, channel: str = "", u=USER, db=DB):
    role(db, w, u)
    return catalog.summary(db, w, {"channel": channel})


@api.get("/{w}/feedback")
def feedback(w: str, topic: str = "", offset: int = 0, limit: int = 100, u=USER, db=DB):
    role(db, w, u)
    check(0 < limit <= 1000 and offset >= 0, "Invalid page", 422)
    f = catalog.Feedback
    q = select(f).where(
        f.w == w,
        f.record.in_(
            catalog.current(db, w, {}).with_only_columns(catalog.Observation.record)
        ),
    )
    if topic:
        q = q.where(f.topic == topic)
    return [
        dict(
            id=x.record,
            text=x.text,
            topic=x.topic,
            sentiment=x.sentiment,
            objection=x.objection,
        )
        for x in db.scalars(q.order_by(f.record).offset(offset).limit(limit))
    ]


@api.post("/{w}/analytics")
def analytics(w: str, f: dict, u=USER, db=DB):
    role(db, w, u)
    a = scope(visible(db, w, light=True), f)
    return dict(
        metrics=metrics(a),
        campaigns=grouped(a, "campaign"),
        channels=grouped(a, "channel"),
        attribution_groups=catalog.summary(db, w, f),
    )


def enqueue(bg, w, id):
    if os.getenv("REDIS_URL"):
        from redis import Redis

        try:
            Redis.from_url(os.environ["REDIS_URL"], socket_timeout=3).rpush(
                "ingest", json.dumps([w, id])
            )
        except Exception:
            logging.warning(
                "Queue unavailable. Recovery scan will dispatch the committed job."
            )
    else:
        bg.add_task(run, w, id)


def upload(db, w, u, name, raw, bg):
    digest = hashlib.sha256(raw).hexdigest()
    check(
        not db.scalar(query(Source, w).where(Source.digest == digest)),
        "File already registered",
        409,
    )
    check(
        len(raw) <= 10000000 and name.split(".")[-1].lower() in FORMATS,
        "Unsupported format or over 10 MB",
        422,
    )
    from sqlalchemy import func

    check(
        db.scalar(select(func.count(Source.id)).where(Source.w == w)) < 50,
        "50 source limit",
        429,
    )
    s = Source(w=w, name=Path(name).name, raw=raw, digest=digest, status="Queued")
    db.add(s)
    audit(db, w, u, "Uploaded " + s.name)
    enqueue(bg, w, s.id)
    return s.id


@api.post("/{w}/upload")
def ingest(w: str, file: UploadFile, bg: BackgroundTasks, u=USER, db=DB):
    role(db, w, u, roles[:3])
    return upload(db, w, u, file.filename, file.file.read(10000001), bg)


@api.post("/{w}/sources/{id}/{action}")
def change(w: str, id: str, action: str, p: dict, bg: BackgroundTasks, u=USER, db=DB):
    role(
        db,
        w,
        u,
        roles[:2] if action in ["delete", "approve"] else roles[:3] + ["Reviewer"],
    )
    s = get(db, Source, w, id)
    check(s)
    if action == "cancel":
        check(s.status in ["Queued", "Processing"])
        s.status = "Cancelled"
    else:
        check(s.status not in ["Queued", "Processing"], "Processing in progress", 409)
        if action == "delete":
            from lifecycle import purge_source

            purge_source(db, w, s)
        elif action == "approve":
            s.data = {**s.data, "approved": not s.data.get("approved")}
        else:
            check(action == "retry")
            rules = p.get("rules", {})
            check(
                isinstance(rules, dict)
                and all(
                    isinstance(k, str) and v in FIELDS + [""] for k, v in rules.items()
                ),
                "Invalid mapping",
                422,
            )
            s.version += 1
            s.stage = 0
            s.status = "Queued"
            s.error = None
            s.data = {
                **s.data,
                "approved": False,
                "rules": p.get("rules", s.data.get("rules", {})),
            }
    audit(db, w, u, action + " " + s.name)
    if action == "retry":
        enqueue(bg, w, id)
    return {}


def digest(v):
    return hashlib.sha256(v.encode()).hexdigest()


@api.post("/bridge/pair")
def pair(p: dict, db=DB):
    check(isinstance(p.get("code"), str), "Code required", 422)
    c = db.scalar(
        select(Connector).where(Connector.pair == digest(p["code"])).with_for_update()
    )
    check(c and time.time() - c.at < 600)
    token = secrets.token_urlsafe(36)
    c.token = digest(token)
    c.pair = None
    db.commit()
    return {"token": token}


def bridge(r: Request, db=DB):
    c = db.scalar(
        select(Connector).where(
            Connector.token
            == digest(r.headers.get("authorization", "").removeprefix("Bearer "))
        )
    )
    check(c, "Revoked", 401)
    return c


@api.post("/bridge/poll")
def poll(p: dict, c=Depends(bridge), db=DB):
    c.seen = time.time()
    c.data = {**c.data, **{k: p.get(k) for k in ["model", "context", "status"]}}
    a = db.scalar(
        query(Task, c.w)
        .where(Task.status == "Pending", Task.at > time.time() - 100)
        .order_by(Task.at)
        .with_for_update(skip_locked=True)
    )
    if a and p["status"] == "Online":
        a.status = "Running"
    else:
        a = None
    db.commit()
    return (
        dict(id=a.id, prompt=a.data["prompt"], choices=a.data.get("choices", 0))
        if a
        else {}
    )


@api.post("/bridge/result/{id}")
def result(id: str, p: dict, c=Depends(bridge), db=DB):
    a = get(db, Task, c.w, id)
    check(a and a.status == "Running")
    a.result = p
    a.status = "Done"
    c.data = {
        **c.data,
        "tokens": p.get("tokens"),
        "latency": p.get("latency"),
        "error": p.get("error"),
    }
    db.commit()


def infer(w, prompt, choices=0, actor=None, request_id=None, usage=None):
    with Session() as d:
        if desktop_model and not d.scalar(query(Connector, w)):
            try:
                response = connector.generate(desktop_model, prompt, choices)
            except Exception as exc:
                raise ValueError(
                    "Local Ollama generation failed. Check AI Model Settings."
                ) from exc
            if usage is not None:
                usage.update(
                    tokens=response["tokens"],
                    prompt_tokens=response["prompt_tokens"],
                    model_latency=response["latency"],
                    hosted_cost=0,
                )
            return response["result"]
        a = Task(
            w=w,
            status="Pending",
            data=dict(
                prompt=prompt, choices=choices, actor=actor, request_id=request_id
            ),
        )
        d.add(a)
        d.commit()
        for i in range(205):
            time.sleep(0.5)
            d.refresh(a)
            d.commit()
            if a.status == "Cancelled":
                raise ValueError("Cancelled")
            if a.status == "Done":
                if a.result.get("error"):
                    raise ValueError(a.result["error"])
                if not isinstance(a.result.get("result"), dict):
                    raise ValueError("Expected structured output")
                if usage is not None:
                    usage.update(
                        tokens=a.result.get("tokens"),
                        prompt_tokens=a.result.get("prompt_tokens"),
                        model_latency=a.result.get("latency"),
                        hosted_cost=0,
                    )
                return a.result["result"]
        a.status = "Cancelled"
        d.commit()
        raise ValueError("Inference timed out")


@api.post("/{w}/chat")
def chat(w: str, p: dict, u=USER, db=DB):
    role(db, w, u, roles[:-1])
    check(
        isinstance(p.get("question"), str) and isinstance(p.get("filters", {}), dict),
        "Check your question and filters",
        422,
    )
    q = p.get("question", "").strip()
    check(0 < len(q) <= 1500, "Enter a question", 422)
    online = health(db.scalar(query(Connector, w)))["status"] == "Online"
    parent = get(db, Chat, w, p["parent"]) if p.get("parent") else None
    check(not p.get("parent") or parent, "Unknown investigation", 404)
    previous = parent.data.get("question", "") if parent else ""
    question = (previous + "\nFollow-up: " + q) if previous else q
    usage = {}
    start = time.perf_counter()

    def generate(prompt, n):
        return infer(w, prompt, n, u.id, p.get("requestId"), usage)

    try:
        out = investigate(
            db, w, question, p.get("filters", {}), generate if online else None
        )
    except ValueError as e:
        raise HTTPException(422, str(e))
    usage["latency"] = round((time.perf_counter() - start) * 1000)
    a = add(
        db,
        Chat,
        w,
        question=q,
        parent=p.get("parent"),
        usage=usage,
        filters=p.get("filters", {}),
        **out,
    )
    audit(db, w, u, "Investigation")

    async def stream():
        for line in out["answer"].splitlines(True):
            yield line
            await asyncio.sleep(0)

    return StreamingResponse(stream(), media_type="text/plain")


def company_details(p):
    fields = {}
    for key, limit in [("domain", 253), ("industry", 80), ("goal", 120)]:
        value = p.get(key, "")
        check(
            isinstance(value, str) and len(value.strip()) <= limit, "Check " + key, 422
        )
        fields[key] = value.strip()
    host = re.sub(r"^https?://", "", fields["domain"].lower()).rstrip("/")
    check(
        not host
        or re.fullmatch(
            r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host
        ),
        "Enter a domain like company.com without a page path",
        422,
    )
    fields["domain"] = host
    return fields


@api.post("/{w}/actions/{action}")
def actions(w: str, action: str, p: dict, u=USER, db=DB):
    editor = roles[:4]
    role(
        db,
        w,
        u,
        editor
        if action in ["experiments", "results", "drafts", "generate", "reports"]
        else roles[:-1]
        if action in ["feedback", "evaluate", "review_score", "cancel"]
        else roles[:2],
    )
    ret = {}
    required = {
        "experiments": ["name"],
        "results": ["experiment"],
        "reports": ["type"],
        "drafts": ["body"],
        "generate": ["product"],
        "invite": ["role", "email"],
        "role": ["id", "role"],
        "settings": ["name", "organization", "profile", "retention"],
        "feedback": ["id", "value"],
        "evaluate": ["ids", "query"],
    }
    check(all(k in p for k in required.get(action, [])), "Missing fields", 422)
    text_fields = {
        "experiments": [
            "name",
            "campaign",
            "control",
            "variant",
            "audience",
            "hypothesis",
            "metric",
            "guardrails",
            "sample_size",
            "duration",
            "stopping_rule",
            "success_criteria",
            "status",
        ],
        "drafts": ["body", "type"],
        "generate": [
            "product",
            "campaign",
            "type",
            "channel",
            "segment",
            "objective",
            "guidelines",
        ],
        "settings": ["profile", "organization", "name"],
        "reports": ["type"],
        "invite": ["email", "role"],
        "role": ["id", "role"],
        "evaluate": ["query"],
    }
    for k in text_fields.get(action, []):
        if k in p:
            check(
                isinstance(p[k], str) and 0 < len(p[k].strip()) <= 10000,
                "Invalid " + k,
                422,
            )
    if action in ["experiments", "results", "drafts"]:
        check(
            all(isinstance(v, (str, int, float)) for v in p.values()),
            "Use simple field values",
            422,
        )
    if action == "results":
        try:
            check(
                all(math.isfinite(float(p[k])) for k in ["control", "variant"]),
                "Numeric measurements required",
                422,
            )
            if "sample_size" in p:
                check(int(p["sample_size"]) > 0, "Enter a positive sample size", 422)
        except (ValueError, KeyError, TypeError):
            raise HTTPException(422, "Check experiment values")
    if action in ["experiments", "results", "drafts", "reports"]:
        check(not any(k.startswith("_") for k in p))
        if action == "results":
            check(get(db, Experiment, w, p["experiment"]))
        if action == "drafts":
            p["status"] = "Unverified edit • review required"
        if action == "reports":
            from reporting import report

            try:
                p = report(db, w, p)
            except ValueError as e:
                raise HTTPException(422, str(e))
        ret = pack(add(db, collections[action], w, **p))
    elif action == "generate":
        docs = [
            a
            for a in visible(db, w)
            if a.data.get("document")
            and get(db, Source, w, a.source).data.get("approved")
        ]
        facts = [
            a for a in docs if a.data.get("product") == p["product"] and p["product"]
        ]
        brand = [a for a in docs if not a.data.get("product")]
        check(
            facts and brand,
            "Approve both product and brand documents in Data Sources",
            422,
        )
        check(
            health(db.scalar(query(Connector, w)))["status"] == "Online",
            "Pair an online model to generate variants",
            422,
        )
        try:
            out = infer(
                w,
                "Write two distinct short invitations to explore the product, under 12 words each. Use imperative language. No factual claims, discounts or delivery promises. Return JSON keys a and b with strings. Brief: "
                + json.dumps(p)[:1500]
                + " Guidelines: "
                + brand[0].text[:800]
                + " Product: "
                + facts[0].text[:800],
            )
        except ValueError as e:
            raise HTTPException(422, str(e))
        for key in ["a", "b"]:
            v = out.get(key)
            check(isinstance(v, str) and 0 < len(v) < 300, "Invalid variants", 422)
            from studio import compose

            body, status = compose(
                p, v, facts[0].data["document"], brand[0].data["document"]
            )
            add(
                db,
                Draft,
                w,
                brief=p,
                body=body,
                status=status,
                citations=[facts[0].id, brand[0].id],
            )
    elif action == "feedback":
        a = get(db, Chat, w, p["id"])
        check(a)
        a.data = {**a.data, "feedback": bool(p["value"])}
    elif action == "review_score":
        ev = get(db, Evaluation, w, p.get("id"))
        check(ev and type(p.get("supported")) is bool)
        ev.data = {**ev.data, "faithfulness": int(p["supported"]), "reviewer": u.name}
    elif action == "evaluate":
        start = time.perf_counter()
        a = visible(db, w)
        truth = set(p["ids"])
        check(
            (truth or p.get("abstain") is True) and truth <= {r.id for r in a},
            "Select relevant records",
            422,
        )
        from quality import evaluate_answer

        try:
            quality = evaluate_answer(db, w, p["query"], truth, a, p)
        except (ValueError, TypeError):
            raise HTTPException(422, "Check expected values")
        hits = retrieve(w, a, p["query"])[:5]
        ranks = [i for i, x in enumerate(hits, 1) if x.id in truth]
        dcg = lambda l: sum(1 / math.log2(i + 1) for i in l)
        add(
            db,
            Evaluation,
            w,
            query=p["query"],
            expected=list(truth),
            hits=[x.id for x in hits],
            **quality,
            precision=len(ranks) / 5,
            recall=len(ranks) / len(truth) if truth else None,
            MRR=1 / min(ranks) if ranks else 0,
            nDCG=dcg(ranks) / dcg(range(1, min(len(truth), 5) + 1)) if truth else None,
            latency=round((time.perf_counter() - start) * 1000),
        )
    elif action == "invite":
        from pydantic import TypeAdapter

        try:
            p["email"] = TypeAdapter(EmailStr).validate_python(p["email"])
        except ValueError:
            raise HTTPException(422, "Enter a valid email")
        check(p["role"] in roles[1:])
        a = add(db, Invite, w, email=p["email"].lower(), role=p["role"])
        ret = {"code": sign.dumps([w, a.id], salt="invite")}
    elif action == "role":
        a = get(db, Member, w, p["id"])
        check(a and a.role != "Owner" and p["role"] in roles[1:])
        a.role = p["role"]
    elif action == "onboard":
        x = db.get(Workspace, w)
        name = p.get("name")
        check(
            isinstance(name, str) and 0 < len(name.strip()) <= 80,
            "Enter a workspace name",
            422,
        )
        x.name = name.strip()
        x.config = {**x.config, **company_details(p), "onboarded": True}
    elif action == "settings":
        x = db.get(Workspace, w)
        x.name = p["name"][:80]
        check(
            str(p["retention"]).isdigit() and 0 <= int(p["retention"]) <= 36500,
            "Retention must be 0–36500 days",
            422,
        )
        x.config = {
            **x.config,
            **company_details({**x.config, **p}),
            "organization": str(p["organization"])[:100],
            "retention": int(p["retention"]),
        }
        u.name = p["profile"][:80]
    elif action in ["pair", "revoke", "cancel"]:
        for a in db.scalars(
            query(Task, w).where(Task.status.in_(["Pending", "Running"]))
        ):
            if action != "cancel" or (
                p.get("requestId")
                and a.data.get("actor") == u.id
                and a.data.get("request_id") == p["requestId"]
            ):
                a.status = "Cancelled"
        if action != "cancel":
            db.execute(delete(Connector).where(Connector.w == w))
        if action == "pair":
            code = secrets.token_urlsafe(18)
            db.add(Connector(w=w, pair=digest(code)))
            ret = dict(code=code)
    else:
        raise HTTPException(404)
    audit(db, w, u, action)
    return ret


from providers import register, configured

register(api, USER, DB, role, roles, upload, audit, check)
import growth_api
growth_api.register(api, USER, DB, role, roles, audit, infer, desktop_model)
app.include_router(api)
if Path("dist").exists():
    app.mount("/", StaticFiles(directory="dist", html=True), name="ui")
