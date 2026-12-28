import json
import os
import re
import time
from decimal import Decimal

from fastapi import HTTPException, Request
from sqlalchemy import update
from starlette.concurrency import run_in_threadpool

import growth as g
import merchant_actions as ops
import payments as rp
from db import (
    Action,
    Connector,
    GrowthExperiment,
    Order,
    PaymentAccount,
    Recommendation,
    Session,
    Workspace,
    query,
    rows,
    select,
    uid,
)
from merchant_actions import require
from providers import box

DEFAULT = {
    "max_amount": 1000000,
    "audiences": [],
    "lists": [],
    "properties": [],
    "rfm": g.DEFAULTS,
}


def policy(db, w):
    return db.get(Workspace, w).config.get("merchant", DEFAULT)


def validate_policy(p):
    require(
        set(p) == set(DEFAULT)
        and type(p["max_amount"]) is int
        and 100 <= p["max_amount"] <= 10**10,
        "Invalid amount limit",
    )
    for k, regex in [
        ("lists", "[0-9]+"),
        ("audiences", "[a-zA-Z0-9]+"),
        ("properties", "[a-zA-Z0-9_]+"),
    ]:
        require(
            isinstance(p[k], list)
            and all(isinstance(v, str) and re.fullmatch(regex, v) for v in p[k]),
            "Invalid " + k,
        )
    r = p["rfm"]
    require(
        isinstance(r, dict)
        and set(r) == set(g.DEFAULTS)
        and all(type(x) is int and 0 < x < 10**12 for x in r.values())
        and r["new_days"] < r["risk_days"] < r["inactive_days"]
        and r["loyal_orders"] >= 2,
        "Check segment thresholds",
    )


def public(x):
    return dict(
        id=x.ref,
        status=x.status,
        created=x.at,
        **{k: v for k, v in x.data.items() if k != "binding"},
    )


def run_due():
    with Session() as db:
        for a in db.scalars(
            select(PaymentAccount).where(PaymentAccount.status == "connected")
        ).all():
            if a.data.get("next", 0) > time.time():
                continue
            try:
                rp.sync(db, a.w)
            except Exception:
                db.rollback()
                a.data = {
                    **a.data,
                    "next": time.time() + 300,
                    "error": "Sync failed. Check provider credentials and quota.",
                }
                db.commit()


def register(api, USER, DB, role, roles, audit, infer, desktop):
    admin = roles[:2]
    root = "/{w}/growth"

    @api.post("/razorpay/webhook/{w}")
    async def webhook(w: str, request: Request, db=DB):
        raw = await request.body()
        require(len(raw) <= 1024 * 1024, "Event too large")
        return await run_in_threadpool(
            rp.receive,
            db,
            w,
            raw,
            request.headers.get("x-razorpay-signature", ""),
            request.headers.get("x-razorpay-event-id", ""),
        )

    @api.post(root + "/connect")
    def connect(w: str, p: dict, u=USER, db=DB):
        role(db, w, u, admin)
        if not os.getenv("TOKEN_KEY"):
            raise HTTPException(503, "Configure TOKEN_KEY on the server")
        require(
            all(
                isinstance(p.get(k), str) and 1 <= len(p[k]) <= 256 and p[k].isascii()
                for k in ("key", "secret", "webhook")
            )
            and re.fullmatch("rzp_test_[a-zA-Z0-9]+", p["key"])
            and len(p["webhook"]) >= 16,
            "Use test credentials and a webhook secret of at least 16 characters",
        )
        a = rp.account(db, w, True)
        if a and a.data["key"] != p["key"]:
            require(
                p.get("same_account") is True,
                "Confirm key rotation belongs to this same test account",
            )
        keys = {k: p[k] for k in ("key", "secret", "webhook")}
        rp.request(keys, "GET", "payments", params={"count": 1})
        if not a:
            a = PaymentAccount(w=w, ref="razorpay", data={})
            db.add(a)
        a.status = "connected"
        a.data = {
            **a.data,
            "vault": box().encrypt(json.dumps(keys).encode()).decode(),
            "key": keys["key"],
            "verified": None,
            "next": 0,
            "error": None,
        }
        audit(db, w, u, "Connected Razorpay test account")
        return {"connected": True}

    @api.post(root + "/disconnect")
    def disconnect(w: str, u=USER, db=DB):
        role(db, w, u, admin)
        a = rp.account(db, w, True)
        if a:
            a.status = "disconnected"
            a.data = {k: v for k, v in a.data.items() if k not in ("vault", "verified")}
            audit(db, w, u, "Revoked Razorpay credentials")
        return {}

    @api.post(root + "/sync")
    def sync(w: str, u=USER, db=DB):
        role(db, w, u, admin)
        counts = rp.sync(db, w)
        audit(db, w, u, "Synchronized Razorpay")
        return counts

    @api.post(root + "/verify")
    def verify(w: str, p: dict, u=USER, db=DB):
        role(db, w, u, admin)
        order = rp.find(db, Order, w, p.get("order"))
        pid = p.get("payment", "")
        require(
            order
            and isinstance(pid, str)
            and re.fullmatch("pay_[A-Za-z0-9]+", pid)
            and isinstance(p.get("signature"), str),
            "Invalid checkout",
        )
        keys = rp.credentials(rp.account(db, w))
        rp.verify(keys["secret"], (order.ref + "|" + pid).encode(), p["signature"])
        result = rp.request(keys, "GET", "payments/" + pid)
        require(
            result["order_id"] == order.ref
            and result["currency"] == order.data["currency"]
            and result["amount"] == order.data["amount"],
            "Payment does not match order",
        )
        rp.merge(db, w, "payment", rp.clean(result))
        audit(db, w, u, "Verified checkout " + pid)
        return {"status": result["status"]}

    @api.post(root + "/policy")
    def settings(w: str, p: dict, u=USER, db=DB):
        role(db, w, u, admin)
        validate_policy(p)
        ws = db.get(Workspace, w)
        ws.config = {**ws.config, "merchant": p}
        audit(db, w, u, "Changed merchant approval and RFM settings")
        return p

    @api.get(root)
    def overview(
        w: str,
        days: int = 30,
        currency: str = "INR",
        model: str = "direct",
        u=USER,
        db=DB,
    ):
        manager = role(db, w, u) in admin
        require(
            1 <= days <= 365
            and re.fullmatch("[A-Z]{3}", currency)
            and model in g.MODELS,
            "Invalid report filters",
        )
        a = rp.account(db, w)
        status = (
            {
                "status": a.status,
                **{
                    k: v
                    for k, v in a.data.items()
                    if k != "vault" and (manager or k != "key")
                },
            }
            if a
            else {}
        )
        conf = policy(db, w)
        report = g.report(db, w, days, currency, model, conf["rfm"])
        experiments = []
        tracked = rows(db, GrowthExperiment, w, 100) if manager else []
        if tracked:
            data = g.ledger(db, w, "INR", "direct")
            for x in tracked:
                d = x.data
                end = min(time.time(), d["executed"] + d["days"] * g.DAY)
                after = g.period(data, d["executed"], end)["total"]
                attributed = g.period(data, d["executed"], end, x.ref)["total"]
                experiments.append(
                    dict(
                        **public(x),
                        after=after,
                        attributed=attributed,
                        change=after["net"] - d["before"]["net"],
                        complete=end >= d["executed"] + d["days"] * g.DAY,
                    )
                )
        for bucket in ("current", "previous"):
            report[bucket]["evidence"] = report[bucket]["evidence"][:30]
        return dict(
            **report,
            connection=status,
            policy=conf if manager else None,
            actions=[public(x) for x in rows(db, Action, w, 200)] if manager else [],
            fields=ops.FIELDS,
            tags=ops.TAGS,
            experiments=experiments,
            recommendations=[public(x) for x in rows(db, Recommendation, w, 20)]
            if manager
            else [],
        )

    @api.post(root + "/ask")
    def ask(w: str, p: dict, u=USER, db=DB):
        role(db, w, u, admin)
        q = p.get("question")
        require(
            isinstance(q, str)
            and 0 < len(q.strip()) <= 1200
            and not re.search(r"@|(?:\d[ -]?){10,}", q),
            "Ask without personal contact details",
        )
        days = p.get("days", 7)
        model = p.get("model", "direct")
        currency = p.get("currency", "INR")
        require(
            type(days) is int
            and 1 <= days <= 365
            and model in g.MODELS
            and isinstance(currency, str)
            and re.fullmatch("[A-Z]{3}", currency),
            "Check filters",
        )
        if not desktop and not db.scalar(query(Connector, w)):
            raise HTTPException(409, "Connect Ollama in AI Model Settings")
        prior = p.get("follow_up")
        context = ""
        if prior:
            parent = rp.find(db, Recommendation, w, prior)
            require(parent, "Unknown investigation")
            context = (
                "Prior question: "
                + parent.data["question"]
                + " Prior answer (unverified): "
                + parent.data["result"]["answer"][:900]
                + " Follow-up: "
            )
        report = g.report(db, w, days, currency, model, policy(db, w)["rfm"])
        try:
            result = g.investigate(
                db, w, report, context + q, lambda prompt: infer(w, prompt, actor=u.id)
            )
        except (ValueError, KeyError, TypeError):
            raise HTTPException(
                503,
                "Unable to verify results or reach Ollama. Refresh and check AI Model Settings.",
            ) from None
        # Money comes only from one explicit merchant-entered amount.
        amounts = re.findall(
            r"(?:₹|INR\s*|Rs\.?\s*)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)(?![\d.])", q, re.I
        )
        if len(amounts) == 1 and re.search(r"payment\s+link", q, re.I):
            result["suggestion"] = {
                "kind": "link",
                "amount": int(Decimal(amounts[0].replace(",", "")) * 100),
                "description": result["recommendation"][:200],
            }
        rec = Recommendation(
            w=w,
            ref=uid(),
            status="proposed",
            data=dict(
                question=q,
                result=result,
                days=days,
                currency=currency,
                model=model,
                follow_up=prior,
            ),
        )
        db.add(rec)
        audit(db, w, u, "Investigated merchant growth")
        return public(rec)

    @api.post(root + "/propose")
    def propose(w: str, p: dict, u=USER, db=DB):
        role(db, w, u, admin)
        kind, params, ref = p.get("kind"), p.get("params"), p.get("id", "")
        require(
            isinstance(ref, str)
            and re.fullmatch("[0-9a-f]{32}", ref)
            and isinstance(kind, str),
            "Invalid idempotency key or type",
        )
        prior = rp.find(db, Action, w, ref)
        if prior:
            require(
                prior.data["kind"] == kind and prior.data["params"] == params,
                "Key already used",
            )
            return public(prior)
        ops.validate(db, w, kind, params, policy(db, w))
        target = ops.provider(kind)
        rec = p.get("recommendation")
        if rec:
            require(rp.find(db, Recommendation, w, rec), "Unknown recommendation")
        a = Action(
            w=w,
            ref=ref,
            status="pending",
            data=dict(
                kind=kind,
                params=params,
                provider=target,
                proposed_by=u.id,
                recommendation=rec,
                binding=ops.binding(db, w, target),
            ),
        )
        db.add(a)
        audit(db, w, u, "Proposed " + kind + " " + ref)
        return public(a)

    @api.post(root + "/actions/{ref}/{decision}")
    def decide(w: str, ref: str, decision: str, u=USER, db=DB):
        role(db, w, u, admin)
        a = rp.find(db, Action, w, ref)
        require(a and decision in ("approve", "reject"), "Invalid decision")
        if a.status != "pending":
            raise HTTPException(409, "Action already reviewed")
        if decision == "approve":
            ops.validate(db, w, a.data["kind"], a.data["params"], policy(db, w))
        state = "executing" if decision == "approve" else "rejected"
        change = db.execute(
            update(Action)
            .where(Action.w == w, Action.ref == ref, Action.status == "pending")
            .values(
                status=state,
                data={
                    **a.data,
                    "decision": decision,
                    "reviewer": u.id,
                    "reviewed": time.time(),
                },
            )
        )
        if change.rowcount != 1:
            raise HTTPException(409, "Action already reviewed")
        audit(db, w, u, decision + " " + ref)
        db.refresh(a)
        if decision == "approve":
            try:
                result = ops.execute(db, w, a)
                a.data = {
                    **a.data,
                    "result": result,
                    "external_id": result.get("id"),
                    "completed": time.time(),
                }
                a.status = "completed"
                db.flush()
            except Exception as exc:
                db.rollback()
                db.refresh(a)
                message = (
                    exc.detail
                    if isinstance(exc, HTTPException)
                    else "Outcome uncertain. Check provider before proposing again."
                )
                a.data = {**a.data, "error": message, "completed": time.time()}
                a.status = "failed"
            audit(db, w, u, a.status + " " + ref)
        return public(a)

    @api.post(root + "/experiments")
    def experiment(w: str, p: dict, u=USER, db=DB):
        role(db, w, u, admin)
        a = rp.find(db, Action, w, p.get("action"))
        days, exposure = p.get("days"), p.get("exposure")
        require(
            a
            and a.status == "completed"
            and a.data["kind"] in ("link", "order", "send", "schedule")
            and type(days) is int
            and 1 <= days <= 365
            and type(exposure) is int
            and exposure >= 0,
            "Choose a completed intervention, period and exposure count",
        )
        t = a.data["params"].get("schedule_at", a.data["completed"])
        require(t <= time.time(), "Campaign has not started")
        before = g.period(g.ledger(db, w, "INR", "direct"), t - days * g.DAY, t)[
            "total"
        ]
        x = GrowthExperiment(
            w=w,
            ref=a.ref,
            status="tracking",
            data=dict(
                executed=t,
                approved=a.data["reviewed"],
                recommended=rp.find(db, Recommendation, w, a.data["recommendation"]).at
                if a.data.get("recommendation")
                else None,
                before=before,
                days=days,
                exposure=exposure,
                recommendation=a.data.get("recommendation"),
                kind=a.data["kind"],
            ),
        )
        db.add(x)
        audit(db, w, u, "Started experiment " + a.ref)
        return public(x)
