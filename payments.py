"""Razorpay test accounts. Monetary amounts remain integer subunits throughout."""

import hashlib
import hmac
import json
import os
import re
import time

import httpx
import redis
from fastapi import HTTPException

from db import (
    Order,
    Payment,
    PaymentAccount,
    PaymentEvent,
    PaymentLink,
    Refund,
    Session,
    query,
    select,
)
from providers import box


def find(db, model, w, ref):
    return db.scalar(query(model, w).where(model.ref == ref))


def account(db, w, lock=False):
    stmt = query(PaymentAccount, w).where(PaymentAccount.ref == "razorpay")
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return db.scalar(stmt)


def credentials(a):
    if not a or a.status != "connected":
        raise HTTPException(409, "Connect Razorpay first")
    return json.loads(box().decrypt(a.data["vault"].encode()))


def rejection(response, method, path):
    # Error descriptions can echo private input. Only expose known categories.
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    error = payload.get("error") if isinstance(payload, dict) else None
    error = error if isinstance(error, dict) else {}
    resource = path.split("/")[0]
    details = [f"HTTP {response.status_code}"]
    field = str(error.get("field") or error.get("parameter") or "")
    description = str(error.get("description", "")).lower()
    if field in ("from", "to", "count", "skip"):
        details.append(f"invalid parameter: {field}")
    elif any(x in description for x in ("authentication", "api key", "invalid key")):
        details.append("check test credentials")
    elif any(
        x in description
        for x in ("permission", "access denied", "not enabled", "not allowed")
    ):
        details.append("check account permissions")
    elif any(x in description for x in ("timestamp", "date range", "time range")):
        details.append("check date range and system clock")
    elif error.get("code") in ("BAD_REQUEST_ERROR", "GATEWAY_ERROR", "SERVER_ERROR"):
        details.append(error["code"])
    return HTTPException(
        502, f"Razorpay rejected {method} /{resource} ({', '.join(details)})"
    )


def request(keys, method, path, body=None, params=None):
    for attempt in range(3):
        try:
            r = httpx.request(
                method,
                "https://api.razorpay.com/v1/" + path,
                auth=(keys["key"], keys["secret"]),
                json=body,
                params=params,
                timeout=15,
            )
            if r.is_success:
                return r.json()
            if r.status_code not in (429, 500, 502, 503, 504):
                raise rejection(r, method, path)
        except httpx.TransportError:
            pass
        if method != "GET" or attempt == 2:
            raise HTTPException(
                502, "Razorpay unavailable. Check provider state before retrying."
            )
        time.sleep(2**attempt)


def verify(secret, raw, sig):
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not re.fullmatch("[a-f0-9]{64}", sig) or not hmac.compare_digest(expected, sig):
        raise HTTPException(401, "Invalid signature")


def category(d):
    text = (
        " ".join(str(v) for k, v in d.items() if k.startswith("error_"))
        .lower()
        .replace("_", " ")
    )
    for label, pattern in [
        ("Insufficient funds", "insufficient|low balance"),
        ("Authentication", "otp|authentication|3d secure|incorrect pin"),
        ("Incorrect details", "invalid|incorrect|expired card"),
        ("Network or technical", "timeout|network|technical|gateway|server"),
        ("Issuer decline", "declin|issuer|bank reject"),
    ]:
        if re.search(pattern, text):
            return label
    return "Unknown"


fields = "amount currency created_at captured_at captured method order_id payment_id reference_id receipt amount_refunded refund_status error_code error_description error_source error_step error_reason short_url expire_by description".split()
tags = "merchant_ref campaign campaign_id ga4_campaign_id utm_campaign utm_medium utm_source first_touch last_touch product customer_ref".split()
models = {
    "payment": Payment,
    "refund": Refund,
    "order": Order,
    "payment_link": PaymentLink,
}


def clean(entity):
    data = {k: entity[k] for k in fields if entity.get(k) is not None}
    notes = entity.get("notes") or {}
    if isinstance(notes, dict):
        data.update({k: str(notes[k])[:200] for k in tags if notes.get(k)})
    return dict(id=entity["id"], status=entity["status"], **data)


def merge(db, w, kind, item, observed=None):
    model = models[kind]
    ref, status = item["id"], item["status"]
    row = find(db, model, w, ref)
    if not row:
        row = model(w=w, ref=ref, status=status, data={})
        db.add(row)
    # Earlier deliveries must never undo settlement or processed refunds.
    rank = {
        "created": 0,
        "pending": 0,
        "attempted": 1,
        "authorized": 1,
        "failed": 2,
        "captured": 3,
        "partially_paid": 3,
        "processed": 4,
        "refunded": 4,
        "paid": 4,
        "cancelled": 4,
        "expired": 4,
    }
    if rank.get(status, 0) < rank.get(row.status, 0):
        # A late link notification can still complete the attribution of a refunded payment.
        if kind == "payment":
            extra = {
                k: item[k]
                for k in [*tags, "link_id", "order_id"]
                if item.get(k) and not row.data.get(k)
            }
            if observed and not row.data.get("captured_at"):
                extra["captured_at"] = observed
            row.data = {**row.data, **extra}
        return row
    d = {**row.data, **item}
    if kind == "payment":
        if status == "failed":
            d["category"] = category(d)
        if observed and status == "captured" and not d.get("captured_at"):
            d["captured_at"] = observed
        d["amount_refunded"] = max(
            d.get("amount_refunded", 0), row.data.get("amount_refunded", 0)
        )
    row.status = status
    row.data = d
    db.flush()
    return row


def receive(db, w, raw, signature, event_id):
    a = account(db, w, True)
    verify(credentials(a)["webhook"], raw, signature)
    if not event_id or len(event_id) > 200:
        raise HTTPException(400, "Missing or invalid event ID")
    if find(db, PaymentEvent, w, event_id):
        return {"duplicate": True}
    try:
        event = json.loads(raw)
        name = event["event"]
        payload = event["payload"]
        if name not in {
            "payment.authorized",
            "payment.failed",
            "payment.captured",
            "refund.created",
            "refund.processed",
            "refund.failed",
            "order.paid",
            "payment_link.paid",
            "payment_link.partially_paid",
            "payment_link.cancelled",
            "payment_link.expired",
        }:
            return {"ignored": True}
        if name.split(".")[0] not in payload:
            raise ValueError
        items = {k: clean(payload[k]["entity"]) for k in models if k in payload}
        if "payment_link" in items and "payment" in items:
            items["payment"]["link_id"] = items["payment_link"]["id"]
        for k, d in items.items():
            if not isinstance(d["id"], str) or not isinstance(d["status"], str):
                raise ValueError
            if k in ("payment", "refund") and (
                not isinstance(d.get("currency"), str)
                or type(d.get("amount")) is not int
                or type(d.get("created_at")) is not int
            ):
                raise ValueError
            if k == "refund" and not d.get("payment_id"):
                raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(400, "Malformed event") from None
    row = PaymentEvent(
        w=w,
        ref=event_id,
        status="queued",
        data={
            "event": name,
            "items": items,
            "observed": event.get("created_at") if name == "payment.captured" else None,
        },
    )
    db.add(row)
    a.data = {**a.data, "verified": time.time()}
    url = os.getenv("REDIS_URL")
    if not url:
        apply_event(db, row)
        return {"processed": True}
    # Commit the authenticated inbox first. Worker recovery handles a lost queue push.
    db.commit()
    try:
        redis.Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2).rpush(
            "merchant-events", json.dumps([w, event_id])
        )
    except redis.RedisError:
        pass
    return {"queued": True}


def apply_event(db, row):
    items = row.data["items"]
    for k, d in items.items():
        merge(db, row.w, k, d, row.data["observed"])
    row.status = "processed"
    row.data = {"event": row.data["event"], "ids": [v["id"] for v in items.values()]}
    db.commit()


def process_event(w, ref):
    with Session() as db:
        account(db, w, True)
        row = find(db, PaymentEvent, w, ref)
        if row and row.status == "queued":
            apply_event(db, row)


def recover_events():
    with Session() as db:
        pending = db.execute(
            select(PaymentEvent.w, PaymentEvent.ref)
            .where(PaymentEvent.status == "queued", PaymentEvent.at < time.time() - 30)
            .order_by(PaymentEvent.at)
            .limit(500)
        ).all()
    for w, ref in pending:
        process_event(w, ref)


def sync(db, w):
    a = account(db, w, True)
    keys = credentials(a)
    end = int(time.time())
    start = max(0, int(a.data.get("last", 0)) - 3600)
    # No cursor on the first sync. Do not send a 1970-to-present date range.
    # Later runs retain the overlap for payments created near the cutoff.
    window = {"from": start, "to": end} if 0 < start < end else {}
    counts = {}
    for path, kind in [
        ("orders", "order"),
        ("payments", "payment"),
        ("refunds", "refund"),
    ]:
        offset = 0
        while True:
            page = request(
                keys,
                "GET",
                path,
                params={**window, "count": 100, "skip": offset},
            )["items"]
            for entity in page:
                merge(db, w, kind, clean(entity))
            offset += len(page)
            if len(page) < 100:
                break
        counts[path] = offset
    # Creation-time pagination alone misses late transitions.
    for model, path, kind, states in [
        (Payment, "payments", "payment", ["authorized", "created"]),
        (Refund, "refunds", "refund", ["pending"]),
    ]:
        for record in db.scalars(query(model, w).where(model.status.in_(states))):
            if record.data.get("created_at", end) < start:
                merge(db, w, kind, clean(request(keys, "GET", path + "/" + record.ref)))
    a.data = {
        **a.data,
        "last": end,
        "next": end + 3600,
        "counts": counts,
        "error": None,
    }
    db.commit()
    return counts
