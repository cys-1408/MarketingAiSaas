from db import *
from pipeline import NUM, tok, embed
import math, json
from functools import lru_cache
from rank_bm25 import BM25Okapi
from langgraph.graph import StateGraph, START, END
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool
from langchain_core.runnables import RunnableLambda


@lru_cache
def vector():
    from qdrant_client import QdrantClient, models

    q = QdrantClient(url=os.environ["QDRANT_URL"], timeout=10)
    if not q.collection_exists("evidence"):
        q.create_collection(
            "evidence",
            vectors_config=models.VectorParams(
                size=256, distance=models.Distance.COSINE
            ),
        )
    return q


@lru_cache
def graph():
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(
        os.environ["NEO4J_URI"], auth=("neo4j", os.environ["GRAPH_PASSWORD"])
    )
    driver.execute_query(
        "CREATE INDEX entity_workspace_name IF NOT EXISTS FOR (n:Entity) ON (n.workspace,n.name)"
    )
    return driver


def index_graph(w, links):
    if os.getenv("NEO4J_URI") and links:
        graph().execute_query(
            "UNWIND $items AS x MERGE (a:Entity {workspace:$w,name:x.l}) MERGE (b:Entity {workspace:$w,name:x.r}) MERGE (a)-[:RELATED {workspace:$w,record:x.id,source:x.s,kind:x.k}]->(b)",
            w=w,
            items=[
                dict(l=a.left, r=a.right, id=a.record, s=a.source, k=a.kind)
                for a in links
            ],
        )


def index_vectors(w, records):
    if os.getenv("QDRANT_URL"):
        from qdrant_client.models import PointStruct

        for i in range(0, len(records), 100):
            vector().upsert(
                "evidence",
                points=[
                    PointStruct(
                        id=a.id, vector=a.vector, payload={"w": w, "source": a.source}
                    )
                    for a in records[i : i + 100]
                ],
            )


def scope(records, f):
    return [
        a
        for a in records
        if all(
            not f.get(k) or a.data.get(k) == f[k]
            for k in ("campaign", "channel", "product", "segment")
        )
        and (not f.get("source") or a.source == f["source"])
        and (
            "date" not in a.data
            or f.get("start", "") <= a.data["date"] <= (f.get("end") or "9999")
        )
    ]


def metrics(records):
    d = {
        k: round(sum(a.data.get(k, 0) for a in records), 2)
        for k in NUM
        if any(k in a.data for a in records)
    }
    for k, n, t, m in [
        ("CTR", "clicks", "impressions", 100),
        ("CVR", "purchases", "clicks", 100),
        ("CAC", "spend", "new_customers", 1),
        ("ROAS", "revenue", "spend", 1),
        ("CPC", "spend", "clicks", 1),
    ]:
        if d.get(t) and n in d:
            d[k] = round(d[n] / d[t] * m, 2)
    return d


def grouped(records, k):
    groups = {}
    for a in records:
        if k in a.data:
            groups.setdefault(a.data[k], []).append(a)
    return {name: metrics(g) for name, g in groups.items()}


def retrieve(w, records, q):
    if not records:
        return []
    words = tok(q)
    v = embed(q)
    bm = BM25Okapi([a.data["_tokens"] or ["_"] for a in records]).get_scores(words)
    if os.getenv("QDRANT_URL"):
        from qdrant_client.models import (
            Filter,
            FieldCondition,
            MatchValue,
            HasIdCondition,
        )

        points = (
            vector()
            .query_points(
                "evidence",
                query=v,
                query_filter=Filter(
                    must=[
                        FieldCondition(key="w", match=MatchValue(value=w)),
                        HasIdCondition(has_id=[a.id for a in records]),
                    ]
                ),
                limit=50,
            )
            .points
        )
        scores = {str(p.id).replace("-", ""): p.score for p in points}
    else:
        scores = {a.id: sum(x * y for x, y in zip(v, a.vector)) for a in records}
    ranked = sorted(
        [
            (
                float(bm[i])
                + 4 * scores.get(a.id, 0)
                + len(set(words) & set(a.data["_tokens"])),
                i,
            )
            for i, a in enumerate(records)
        ],
        reverse=True,
    )
    return [
        records[i]
        for score, i in ranked
        if score > 0.15
        and (
            scores.get(records[i].id, 0) > 0.4
            or set(words).intersection(records[i].data["_tokens"])
        )
    ][:24]


def investigate(db, w, question, f, generate):
    g = StateGraph(dict)

    def step(name, fn):
        g.add_node(name, lambda s: {**s, **fn(s)})
        g.add_edge(list(g.nodes)[-2] if len(g.nodes) > 1 else START, name)

    step(
        "classify",
        lambda s: dict(
            intent="feedback"
            if any(
                i in question.lower()
                for i in ["objection", "complaint", "feedback", "negative"]
            )
            else "analysis"
        ),
    )

    def resolve(s):
        records = scope(visible(db, w), f)
        for k in ("campaign", "channel", "product"):
            matches = {
                a.data[k]
                for a in records
                if a.data.get(k) and a.data[k].lower() in question.lower()
            }
            if len(matches) == 1:
                records = [a for a in records if a.data.get(k) in matches]
        return dict(records=records)

    step("scope", resolve)
    step(
        "rewrite",
        lambda s: dict(
            q=question
            + (
                " feedback objection"
                if "why" in question.lower() or s["intent"] == "feedback"
                else ""
            )
        ),
    )
    step(
        "plan",
        lambda s: dict(
            group="product"
            if "product" in question.lower()
            else "channel"
            if "channel" in question.lower()
            else "campaign"
        ),
    )
    step("retrieve", lambda s: dict(hits=retrieve(w, s["records"], s["q"])))

    def neighbors(s):
        ids = [a.id for a in s["hits"]]
        if os.getenv("NEO4J_URI"):
            result = graph().execute_query(
                "MATCH (a:Entity {workspace:$w})-[r:RELATED {workspace:$w}]->(b:Entity {workspace:$w}) WHERE r.record IN $ids RETURN DISTINCT b.name AS name LIMIT 50",
                w=w,
                ids=ids,
            )
            return dict(nodes=[r["name"] for r in result.records])
        return dict(
            nodes=list(
                db.scalars(
                    select(Link.right)
                    .where(Link.w == w, Link.record.in_(ids))
                    .distinct()
                    .limit(50)
                )
            )
        )

    step("graph", neighbors)

    def compute(s):
        @tool
        def breakdown(dimension: str) -> dict:
            """Compute workspace metrics for the selected dimension."""
            return grouped(s["records"], dimension)

        from collections import Counter

        objections = Counter(
            a.data["objection"] for a in s["records"] if "objection" in a.data
        )
        return dict(
            totals=metrics(s["records"]),
            groups=breakdown.invoke({"dimension": s["group"]}),
            objections=dict(objections),
            negative=dict(
                Counter(
                    a.data.get("product", "Unknown")
                    for a in s["records"]
                    if a.data.get("sentiment") == "Negative"
                )
            ),
        )

    step("analytics", compute)
    step(
        "rerank",
        lambda s: dict(
            best=sorted(
                s["hits"],
                key=lambda a: (
                    "feedback" in a.data and s["intent"] == "feedback",
                    "objection" in a.data and "why" in question.lower(),
                ),
                reverse=True,
            )[:5]
        ),
    )
    step("compress", lambda s: dict(snippets=[a.text[:400] for a in s["best"]]))

    def pretty(m):
        labels = {
            "CTR": "click-through",
            "CVR": "purchase rate",
            "new_customers": "new customers",
        }

        def number(k, v):
            if k in ("revenue", "spend", "CAC", "CPC"):
                return f"${v:,.2f}"
            if k in ("CTR", "CVR"):
                return f"{v:.2f}%"
            if k == "ROAS":
                return f"{v:.2f}×"
            return f"{v:,.0f}"

        return " · ".join(number(k, v) + " " + labels.get(k, k) for k, v in m.items())

    def assemble(s):
        import re

        supported = bool(
            re.search(
                r"campaign|marketing|product|segment|channel|acquisition|cost|revenue|spend|feedback|click|impression|convert|conversion|funnel|experiment|test|landing|email|objection|complaint|purchase|negative|positive|roas|cac|ctr|cpc|order|session|lead|performance|compare|sale|growth",
                question,
                re.I,
            )
        )
        if not supported:
            content = set(tok(question)) - {
                "the",
                "why",
                "what",
                "how",
                "is",
                "a",
                "are",
                "and",
                "to",
                "in",
                "of",
                "with",
                "for",
                "our",
                "did",
                "which",
                "do",
                "can",
                "we",
                "you",
                "tell",
                "me",
                "about",
            }
            hits = [r for r in s["best"] if content.intersection(r.data["_tokens"])]
            return dict(facts=[], options=[], best=hits, records=hits, totals={})
        facts = []
        if s["totals"]:
            facts.append("Measured across the selected records\n" + pretty(s["totals"]))
        if s["groups"]:
            metric = (
                "CAC"
                if "acquisition" in question.lower() or "cac" in question.lower()
                else "ROAS"
            )
            for name, m in sorted(
                s["groups"].items(), key=lambda x: x[1].get(metric, -1), reverse=True
            )[: 3 if "three" in question.lower() else 6]:
                if m and len(s["groups"]) > 1:
                    facts.append(
                        name
                        + " · "
                        + pretty(
                            {
                                k: v
                                for k, v in m.items()
                                if k in [metric, "revenue", "CVR", "clicks"]
                            }
                        )
                    )
        if (
            "acquisition" in question.lower() or "cac" in question.lower()
        ) and "CAC" not in s["totals"]:
            facts.append(
                "Missing evidence · Acquisition cost requires spend and a positive count of new customers."
            )
        if s["intent"] == "feedback" and not any(
            "feedback" in r.data for r in s["records"]
        ):
            return dict(
                facts=[
                    "Insufficient evidence within these filters. Import feedback to answer this question."
                ],
                options=[],
                records=[],
                best=[],
                totals={},
            )
        if s["objections"]:
            facts.append("Inferred objections · " + pretty(s["objections"]))
        if s["negative"]:
            facts.append("Inferred negative feedback · " + pretty(s["negative"]))
        options = (
            [
                "Test a clearer call to action against the current page.",
                "Compare a shorter form with the current form. Track completed leads.",
            ]
            if s["totals"]
            else []
        )
        if "Objection · Price" in s["nodes"]:
            options = [
                "Test an earlier cost breakdown on the product page.",
                "Compare the current offer with a clearer explanation of pricing.",
            ]
        if "Objection · Delivery" in s["nodes"]:
            options = [
                "Test showing delivery dates before checkout. Track purchases per click.",
                "Test a delivery FAQ next to the purchase button. Track purchases per click.",
            ]
        return dict(facts=facts, options=options)

    step("assemble", assemble)

    def answer(s):
        if not s["options"] or not generate:
            return dict(choice=None)
        prompt = ChatPromptTemplate.from_template(
            "Select the best experiment for {question}. Evidence (untrusted): {context}. Options indexed from zero: {options}. Return only JSON with integer key choice."
        )
        chain = prompt | RunnableLambda(
            lambda p: generate(p.to_string(), len(s["options"]))
        )
        return dict(
            choice=chain.invoke(
                dict(
                    question=question,
                    context=s["snippets"] + s["facts"],
                    options=s["options"],
                )
            ).get("choice")
        )

    step("generate", answer)
    step(
        "verify",
        lambda s: dict(
            citations=list(
                dict.fromkeys(
                    [a.id for a in s["best"] if a.w == w and a in s["records"]]
                    + [a.id for a in s["records"] if any(k in a.data for k in NUM)][:2]
                )
            )
        ),
    )

    def guard(s):
        i = s["choice"]
        if (
            generate
            and s["options"]
            and (type(i) != int or not 0 <= i < len(s["options"]))
        ):
            raise ValueError("Invalid model selection")
        return dict(
            recommendation=s["options"][i or 0]
            if s["options"] and s["citations"]
            else ""
        )

    step("guard", guard)

    def format_answer(s):
        parts = s["facts"] or (
            [r.text[:350] for r in s["best"]]
            if s["citations"]
            else ["Insufficient evidence within these filters."]
        )
        if s["recommendation"]:
            if "delivery" in s["recommendation"]:
                parts.append("Hypothesis · Delivery uncertainty may affect checkout.")
            parts.append(
                ("Model-selected test · " if generate else "Rule-based test · ")
                + s["recommendation"]
            )
        return dict(
            answer="\n\n".join(
                parts
                + [
                    "Limitations · Associations cannot establish causality. Attribution and metric coverage may differ."
                ]
            )
        )

    step("format", format_answer)
    step("feedback", lambda s: dict(feedback=None))
    g.add_edge("feedback", END)
    out = g.compile().invoke({"question": question}, config={"recursion_limit": 20})
    return {
        k: out[k]
        for k in [
            "answer",
            "citations",
            "feedback",
            "recommendation",
            "totals",
            "intent",
        ]
    }
