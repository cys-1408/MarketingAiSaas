from db import *
from search import metrics, grouped, scope
from collections import Counter


def report(db, w, p):
    f = p.get("filters", {})
    kind = p["type"]
    space = db.get(Workspace, w)
    a = scope(visible(db, w), f)
    names = {s.id: s.name for s in rows(db, Source, w)}
    summary = None
    if kind == "AI investigation":
        chat = db.scalar(query(Chat, w).order_by(Chat.at.desc()))
        if not chat:
            raise ValueError("Start an investigation first")
        f = chat.data["filters"]
        a = [r for r in visible(db, w) if r.id in chat.data["citations"]]
        summary = chat.data["question"] + "\n" + chat.data["answer"]
    if kind == "Customer feedback":
        a = [r for r in a if r.data.get("feedback")]
        summary = "Inferred sentiment counts · " + str(
            dict(Counter(r.data["sentiment"] for r in a))
        )
    if not a:
        raise ValueError("No matching evidence")
    fields = {
        "Customer feedback": ["date", "campaign", "feedback", "topic", "sentiment"],
        "Funnel analysis": [
            "date",
            "campaign",
            "impressions",
            "clicks",
            "sessions",
            "leads",
            "purchases",
        ],
        "AI investigation": ["date", "campaign", "feedback", "document"],
    }.get(
        kind,
        [
            "date",
            "campaign",
            "channel",
            "spend",
            "clicks",
            "purchases",
            "revenue",
            "attribution",
        ],
    )
    lines = [fields + ["Source", "Version", "Record", "Citation"]] + [
        [r.data.get(k, "") for k in fields] + [names[r.source], r.version, r.line, r.id]
        for r in a
    ]
    groups = (
        grouped(a, "channel" if kind == "Channel performance" else "campaign")
        if kind
        in ["Campaign performance", "Campaign comparison", "Channel performance"]
        else {}
    )
    return dict(
        type=kind,
        filters=f,
        summary=summary,
        lines=lines,
        groups=groups,
        metrics=chat.data["totals"] if kind == "AI investigation" else metrics(a),
        workspace=space.name + (" · Synthetic demo" if space.demo else ""),
        references=[r.id for r in a],
    )
