import os, time, uuid
from dotenv import load_dotenv

load_dotenv()
from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    JSON,
    LargeBinary,
    ForeignKey,
    UniqueConstraint,
    create_engine,
    select,
    delete,
)
from sqlalchemy.orm import declarative_base, sessionmaker

engine = create_engine(
    os.getenv("DATABASE_URL", "sqlite:///copilot.db"), pool_pre_ping=True
)
Session = sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()


def uid():
    return uuid.uuid4().hex


def key():
    return Column(String, primary_key=True, default=uid)


def fk(t):
    return Column(String, ForeignKey(t + ".id"), nullable=False, index=True)


class User(Base):
    __tablename__ = "users"
    id = key()
    email = Column(String, unique=True)
    password = Column(String)
    name = Column(String)
    revision = Column(Integer, default=0)


class Workspace(Base):
    __tablename__ = "workspaces"
    id = key()
    name = Column(String)
    demo = Column(Integer, default=0)
    config = Column(JSON, default=dict)


class Scoped:
    id = key()
    w = fk("workspaces")
    at = Column(Float, default=time.time)
    data = Column(JSON, default=dict)


class Member(Scoped, Base):
    __tablename__ = "memberships"
    user = fk("users")
    role = Column(String)
    __table_args__ = (UniqueConstraint("w", "user"),)


class Source(Scoped, Base):
    __tablename__ = "sources"
    name = Column(String)
    version = Column(Integer, default=1)
    raw = Column(LargeBinary)
    status = Column(String)
    stage = Column(Integer, default=0)
    error = Column(String)
    digest = Column(String)
    __table_args__ = (UniqueConstraint("w", "digest"),)


class Record(Scoped, Base):
    __tablename__ = "evidence_records"
    source = fk("sources")
    version = Column(Integer)
    line = Column(Integer)
    text = Column(String)
    vector = Column(JSON)


class Link(Scoped, Base):
    __tablename__ = "relationships"
    source = fk("sources")
    record = fk("evidence_records")
    left = Column(String)
    right = Column(String)
    kind = Column(String)


class Task(Scoped, Base):
    __tablename__ = "inference_requests"
    status = Column(String)
    result = Column(JSON)


class Connector(Scoped, Base):
    __tablename__ = "connectors"
    token = Column(String, unique=True)
    pair = Column(String, unique=True)
    seen = Column(Float, default=0)


class Integration(Scoped, Base):
    __tablename__ = "integration_connections"
    secret = Column(String)


def table(name):
    return type(name, (Scoped, Base), {"__tablename__": name})


Version = table("source_versions")
Job = table("ingestion_jobs")
Stage = table("ingestion_stage_runs")
Mapping = table("mapping_reviews")
Audit = table("audit_events")
Experiment = table("experiments")
Result = table("experiment_results")
Draft = table("drafts")
Chat = table("conversation_sessions")
Evaluation = table("evaluation_runs")
Report = table("reports")
Invite = table("invitations")
Sync = table("sync_runs")


def query(t, w):
    return select(t).where(t.w == w)


def rows(db, t, w, limit=None):
    q = query(t, w).order_by(t.at.desc())
    return db.scalars(q.limit(limit) if limit else q).all()


def get(db, t, w, id):
    return db.scalar(query(t, w).where(t.id == id))


def add(db, t, w, **data):
    obj = t(w=w, data=data)
    db.add(obj)
    db.flush()
    return obj


def visible(db, w, light=False):
    from sqlalchemy.orm import defer

    q = query(Record, w)
    if os.getenv("QDRANT_URL") or light:
        q = q.options(defer(Record.vector))
    if light:
        q = q.options(defer(Record.text))
    return db.scalars(
        q.join(Source)
        .where(
            Source.w == w, Source.status == "Ready", Source.version == Record.version
        )
        .order_by(Record.line)
    ).all()


def merchant_table(name):
    # Provider identifiers and idempotency keys are unique only within a tenant.
    return type(
        name,
        (Scoped, Base),
        {
            "__tablename__": name,
            "ref": Column(String, nullable=False),
            "status": Column(String, nullable=False),
            "__table_args__": (UniqueConstraint("w", "ref"),),
        },
    )


PaymentAccount = merchant_table("payment_connections")
Order = merchant_table("payment_orders")
Payment = merchant_table("payment_transactions")
Refund = merchant_table("payment_refunds")
PaymentEvent = merchant_table("payment_events")
PaymentLink = merchant_table("payment_links")
Action = merchant_table("action_executions")
Recommendation = merchant_table("growth_recommendations")
GrowthExperiment = merchant_table("growth_experiments")
