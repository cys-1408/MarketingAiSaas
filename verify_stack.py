"""Run inside the isolated verification project only. Creates a temporary workspace."""

import os, time, secrets, sys
from uuid import uuid4

if __name__ == "__main__":
    if os.getenv("VERIFY_DISPOSABLE_STACK") != "1" or not os.environ.get("QDRANT_URL"):
        sys.exit("Use the disposable verification project described in TESTING.md")
    from app import app
    from fastapi.testclient import TestClient
    from search import graph, vector
    from redis import Redis
    from qdrant_client.models import Filter, FieldCondition, MatchValue
    from db import *

    redis = Redis.from_url(os.environ["REDIS_URL"])
    assert redis.ping()
    with TestClient(
        app, base_url="https://testserver/api/v1/", headers={"X-Copilot": "1"}
    ) as c:

        def signup():
            w = (
                c.post(
                    "auth/register",
                    json={
                        "email": uuid4().hex + "@example.com",
                        "password": secrets.token_hex(18),
                        "workspace": "Stack verification",
                    },
                )
                .raise_for_status()
                .json()["workspace"]
            )
            return c, w

        _, other = signup()
        c.post("auth/logout", json={}).raise_for_status()
        c, w = signup()
        assert c.get(other + "/state").status_code == 403
        assert c.post("auth/demo").status_code == 404

        def state():
            return c.get(w + "/state").raise_for_status().json()

        def wait_for(status):
            for _ in range(180):
                row = state()["sources"][0]
                if row["status"] == status:
                    return row
                if row["status"] == "Failed":
                    raise RuntimeError(row["error"])
                time.sleep(1)
            raise RuntimeError("Timed out waiting for " + status)

        source = (
            c.post(
                w + "/upload",
                files={
                    "file": (
                        "validation.csv",
                        b"campaign,channel,spend,clicks,purchases,sales,feedback\nCheck,Email,40,12,2,100,When will my delivery arrive?",
                    )
                },
            )
            .raise_for_status()
            .json()
        )
        print("Dispatched source", source, flush=True)
        assert wait_for("Review")["stage"] == 7
        c.post(
            w + "/sources/" + source + "/retry", json={"rules": {"sales": "revenue"}}
        ).raise_for_status()
        assert wait_for("Ready")["stage"] == 19

        def count():
            conditions = Filter(
                must=[FieldCondition(key="w", match=MatchValue(value=w))]
            )
            q = vector().count("evidence", count_filter=conditions, exact=True).count
            g = (
                graph()
                .execute_query(
                    "MATCH (n:Entity {workspace:$w}) RETURN count(n) AS n", w=w
                )
                .records[0]["n"]
            )
            return q, g

        q, g = count()
        assert q == 1 and g > 0
        with Session() as db:
            assert engine.dialect.name == "postgresql" and len(rows(db, Stage, w)) == 26
        assert c.post(w + "/analytics", json={}).json()["metrics"]["ROAS"] == 2.5
        assert (
            c.post(w + "/search", json={"query": "delivery"}).json()[0]["source"]
            == source
        )
        assert c.post(other + "/search", json={"query": "delivery"}).status_code == 403
        answer = (
            c.post(w + "/chat", json={"question": "Why are email purchases low?"})
            .raise_for_status()
            .text
        )
        assert "Delivery" in answer and state()["chats"][0]["citations"]
        report = (
            c.post(
                w + "/actions/reports",
                json={"type": "Campaign comparison", "filters": {}},
            )
            .raise_for_status()
            .json()
        )
        assert report["metrics"]["revenue"] == 100
        print(
            "Verified relational stages, analytics, tenant scope, vectors, graph, investigation and report",
            q,
            g,
            flush=True,
        )
        from lifecycle import maintain

        c.post(
            w + "/actions/settings",
            json=dict(name="Check", profile="QA", organization="Check", retention=1),
        ).raise_for_status()
        with Session() as db:
            maintain(db, w, time.time() + 90000)
        assert count() == (0, 0) and not state()["sources"] and not state()["reports"]
        print("Verified SQL, Qdrant, Neo4j and report expiry", flush=True)
