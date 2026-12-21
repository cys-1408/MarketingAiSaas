"""Normalized campaign catalog and source-linked observations."""

from db import (
    Base,
    Column,
    String,
    Float,
    Integer,
    ForeignKey,
    Record,
    Source,
    select,
    delete,
    fk,
)
from sqlalchemy import Index, or_, exists, func
from hashlib import sha256
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert


def dimension(table):
    return type(
        table,
        (Base,),
        dict(
            __tablename__=table,
            id=Column(String, primary_key=True),
            w=fk("workspaces"),
            name=Column(String, nullable=False),
            attribution=Column(String),
        ),
    )


Campaign = dimension("campaigns")
Product = dimension("products")
Segment = dimension("segments")
Message = dimension("messages")
LandingPage = dimension("landing_pages")
dimensions = dict(
    campaign=Campaign,
    product=Product,
    segment=Segment,
    message=Message,
    landing_page=LandingPage,
)


class Observation(Base):
    __tablename__ = "campaign_metrics"
    record = Column(
        String, ForeignKey("evidence_records.id", ondelete="CASCADE"), primary_key=True
    )
    w = fk("workspaces")
    source = fk("sources")
    date = Column(String)
    channel = Column(String)
    campaign = Column(String, ForeignKey("campaigns.id"), index=True)
    product = Column(String, ForeignKey("products.id"))
    segment = Column(String, ForeignKey("segments.id"))
    message = Column(String, ForeignKey("messages.id"))
    landing_page = Column(String, ForeignKey("landing_pages.id"))
    spend = Column(Float)
    revenue = Column(Float)
    clicks = Column(Float)
    impressions = Column(Float)
    sessions = Column(Float)
    leads = Column(Float)
    purchases = Column(Float)
    new_customers = Column(Float)
    __table_args__ = (Index("ix_metric_scope", "w", "date", "channel"),)


class Feedback(Base):
    __tablename__ = "feedback_items"
    record = Column(
        String,
        ForeignKey("campaign_metrics.record", ondelete="CASCADE"),
        primary_key=True,
    )
    w = fk("workspaces")
    text = Column(String, nullable=False)
    sentiment = Column(String)
    topic = Column(String)
    objection = Column(String)
    __table_args__ = (Index("ix_feedback_scope", "w", "topic", "sentiment"),)


def index_records(db, w, records):
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    entities = {k: {} for k in dimensions}
    facts = []
    feedback = []
    for r in records:
        if r.w != w:
            raise ValueError("Workspace mismatch")
        x = r.data
        item = dict(record=r.id, w=w, source=r.source)
        for k in "date channel spend revenue clicks impressions sessions leads purchases new_customers".split():
            item[k] = x.get(k)
        for k in dimensions:
            item[k] = None
            if not x.get(k):
                continue
            attribution = x.get("attribution", "") if k == "campaign" else ""
            id = sha256(repr((w, k, x[k], attribution)).encode()).hexdigest()
            entities[k][id] = dict(w=w, name=x[k], id=id, attribution=attribution)
            item[k] = id
        facts.append(item)
        if x.get("feedback"):
            feedback.append(
                dict(
                    record=r.id,
                    w=w,
                    text=x["feedback"],
                    topic=x.get("topic"),
                    objection=x.get("objection"),
                    sentiment=x.get("sentiment"),
                )
            )
    for table, items in [
        (dimensions[k], list(entities[k].values())) for k in dimensions
    ] + [(Observation, facts), (Feedback, feedback)]:
        for i in range(0, len(items), 250):
            db.execute(
                insert(table.__table__).on_conflict_do_nothing(), items[i : i + 250]
            )


def purge_catalog(db, w, sid):
    ids = select(Observation.record).where(
        Observation.w == w, Observation.source == sid
    )
    db.execute(delete(Feedback).where(Feedback.w == w, Feedback.record.in_(ids)))
    db.execute(delete(Observation).where(Observation.w == w, Observation.source == sid))
    for key, t in dimensions.items():
        db.execute(
            delete(t).where(
                t.w == w,
                ~exists().where(Observation.w == w, getattr(Observation, key) == t.id),
            )
        )


def current(db, w, f):
    q = (
        select(Observation)
        .join(Record, Record.id == Observation.record)
        .join(Source, Source.id == Observation.source)
        .where(
            Observation.w == w,
            Record.w == w,
            Source.w == w,
            Source.version == Record.version,
            Source.status == "Ready",
        )
    )
    for k, t in dimensions.items():
        if f.get(k):
            q = q.join(t, getattr(Observation, k) == t.id).where(
                t.w == w, t.name == f[k]
            )
    if f.get("channel"):
        q = q.where(Observation.channel == f["channel"])
    if f.get("source"):
        q = q.where(Observation.source == f["source"])
    if f.get("start"):
        q = q.where(or_(Observation.date == None, Observation.date >= f["start"]))
    if f.get("end"):
        q = q.where(or_(Observation.date == None, Observation.date <= f["end"]))
    return q


def summary(db, w, f):
    scope = current(db, w, f).subquery()
    dims = list(
        db.execute(
            select(Campaign.name, Campaign.attribution, func.count(scope.c.record))
            .join(scope, Campaign.id == scope.c.campaign)
            .where(Campaign.w == w)
            .group_by(Campaign.id, Campaign.name, Campaign.attribution)
            .order_by(Campaign.name)
        )
    )
    return [dict(campaign=a, attribution=b, records=c) for a, b, c in dims]
