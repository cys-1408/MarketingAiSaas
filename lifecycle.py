"""Source deletion and retention share the same workspace and version boundaries."""

from db import *


def purge_source(db, w, s):
    if s.w != w or s.status in ["Queued", "Processing"]:
        raise ValueError("Source is busy or unavailable")
    sid = s.id
    from search import graph, vector

    if os.getenv("NEO4J_URI"):
        graph().execute_query(
            "MATCH ()-[r:RELATED {workspace:$w,source:$s}]->() DELETE r", w=w, s=sid
        )
        graph().execute_query(
            "MATCH (n:Entity {workspace:$w}) WHERE NOT (n)--() DELETE n", w=w
        )
    if os.getenv("QDRANT_URL"):
        from qdrant_client.models import Filter, FieldCondition, MatchValue

        vector().delete(
            "evidence",
            Filter(
                must=[
                    FieldCondition(key=k, match=MatchValue(value=v))
                    for k, v in [("w", w), ("source", sid)]
                ]
            ),
            wait=True,
        )
    from catalog import purge_catalog

    purge_catalog(db, w, sid)
    for t in [Link, Record]:
        db.execute(delete(t).where(t.w == w, t.source == sid))
    jobs = set()
    for t in [Job, Mapping, Version]:
        for a in rows(db, t, w):
            if a.data.get("source") == sid:
                if t is Job:
                    jobs.add(a.id)
                db.delete(a)
    for a in rows(db, Stage, w):
        if a.data.get("job") in jobs:
            db.delete(a)
    db.delete(s)


def maintain(db, w, now):
    from sqlalchemy import update

    days = db.get(Workspace, w).config.get("retention", 0)
    for s in db.scalars(query(Source, w)):
        if s.status == "Processing":
            job = db.scalar(
                query(Job, w)
                .where(Job.data["source"].as_string() == s.id)
                .order_by(Job.at.desc())
            )
            if job:
                last = db.scalar(
                    query(Stage, w)
                    .where(Stage.data["job"].as_string() == job.id)
                    .order_by(Stage.at.desc())
                )
                if (last or job).at < now - 3600:
                    db.execute(
                        update(Source)
                        .where(
                            Source.w == w,
                            Source.id == s.id,
                            Source.status == "Processing",
                        )
                        .values(
                            status="Failed",
                            error="Worker interrupted. Reprocess this source.",
                        )
                    )
        elif days and s.status != "Queued" and s.at < now - days * 86400:
            purge_source(db, w, s)
            add(db, Audit, w, actor="Retention worker", event="Expired source " + s.id)
    for typ in [Task, Invite]:
        db.execute(
            delete(typ).where(
                typ.w == w, typ.at < now - (86400 if typ is Task else 604800)
            )
        )
    if days:
        for typ in [Chat, Report, Draft, Evaluation]:
            db.execute(delete(typ).where(typ.w == w, typ.at < now - days * 86400))
    db.commit()
