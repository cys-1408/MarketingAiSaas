"""Workspace reporting and evidence-backed growth investigations."""

import hashlib
import json
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations

from langgraph.graph import END, START, StateGraph

from catalog import Campaign
from db import Order, Payment, PaymentLink, Refund, query, rows, visible
from search import metrics

DAY = 86400
DEFAULTS = {
    "engagement_clicks": 5,
    "new_days": 30,
    "risk_days": 60,
    "inactive_days": 120,
    "loyal_orders": 4,
    "high_value": 1000000,
}
MODELS = ("direct", "first_touch", "last_touch", "utm_campaign")


def day(t):
    return datetime.fromtimestamp(t, timezone.utc).date().isoformat()


def empty():
    return dict(
        attempts=0, captures=0, failed=0, gross=0, refunds=0, net=0, success_pct=None
    )


def finish(d):
    d["net"] = d["gross"] - d["refunds"]
    if d["attempts"]:
        d["success_pct"] = round(100 * d["captures"] / d["attempts"], 2)
    return d


def ledger(db, w, currency, model):
    orders = {x.ref: x.data for x in rows(db, Order, w)}
    links = {x.ref: x.data for x in rows(db, PaymentLink, w)}
    names = {x.id: x.name for x in db.scalars(query(Campaign, w))}
    records = visible(db, w, light=True)
    external = defaultdict(set)
    for record in records:
        d = record.data
        if not d.get("campaign"):
            continue
        if d.get("ga4_campaign_id") and d["ga4_campaign_id"] != "(not set)":
            external[d["ga4_campaign_id"]].add(d["campaign"])
        if d.get("attribution", "").startswith(("Google Ads · ", "Meta Ads · ")):
            external[d["attribution"].split(" · ")[-1]].add(d["campaign"])
    for identifier, choices in external.items():
        if len(choices) == 1:
            names[identifier] = next(iter(choices))
    by_receipt = {x["receipt"]: x for x in orders.values() if x.get("receipt")}
    by_ref = {x["reference_id"]: x for x in links.values() if x.get("reference_id")}
    attempts = {}
    for row in rows(db, Payment, w):
        p = row.data
        if p["currency"] != currency:
            continue
        ref = p.get("merchant_ref")
        d = {
            **by_receipt.get(ref, {}),
            **by_ref.get(ref, {}),
            **orders.get(p.get("order_id"), {}),
            **links.get(p.get("link_id"), {}),
            **p,
        }
        direct = d.get("campaign") or d.get("campaign_id") or d.get("ga4_campaign_id")
        key = direct if model == "direct" else d.get(model)
        customer = d.get("customer_ref")
        attempts[row.ref] = dict(
            id=row.ref,
            at=p["created_at"],
            captured_at=(p.get("captured_at") or p["created_at"])
            if row.status in ("captured", "refunded")
            else None,
            capture_time_estimated=row.status in ("captured", "refunded")
            and not p.get("captured_at"),
            amount=p["amount"],
            order=p.get("order_id") or ref or row.ref,
            collected=row.status in ("captured", "refunded"),
            status=row.status,
            campaign=names.get(key, key) or "Unattributed",
            product=d.get("product"),
            customer=hashlib.sha256((w + "|" + customer).encode()).hexdigest()[:20]
            if customer
            else None,
            method=p.get("method"),
            category=p.get("category"),
            source=d.get("utm_source"),
            medium=d.get("utm_medium"),
            reference=d.get("merchant_ref")
            or d.get("reference_id")
            or d.get("receipt"),
        )
    refunds = [
        dict(
            id=r.ref,
            at=r.data["created_at"],
            amount=r.data["amount"],
            payment=r.data["payment_id"],
            status=r.status,
        )
        for r in rows(db, Refund, w)
        if r.data.get("currency") == currency
    ]
    return attempts, refunds, records


def profiles(payments, refunds, settings, now):
    customers = {}
    baskets = defaultdict(set)
    for p in payments.values():
        if not p["customer"] or not p["collected"] or p["captured_at"] > now:
            continue
        c = customers.setdefault(
            p["customer"],
            dict(customer=p["customer"], history=[], refunds=[], monetary=0),
        )
        c["history"].append(p)
        c["monetary"] += p["amount"]
        if p["product"]:
            baskets[(p["customer"], p["order"])].update(
                x.strip() for x in p["product"].split(",") if x.strip()
            )
    for r in refunds:
        key = payments.get(r["payment"], {}).get("customer")
        if key in customers and r["at"] <= now:
            customers[key]["refunds"].append(r)
    segments = Counter()
    for c in customers.values():
        dates = sorted(p["captured_at"] for p in c["history"])
        days = int((now - dates[-1]) / DAY)
        n = len({p["order"] for p in c["history"]})
        labels = []
        if n == 1 and days <= settings["new_days"]:
            labels.append("New")
        if n == 1 and days > settings["new_days"]:
            labels.append("One-time")
        if n >= 2:
            labels.append("Repeat")
        if n >= settings["loyal_orders"]:
            labels.append("Loyal")
        if c["monetary"] >= settings["high_value"]:
            labels.append("High-value")
        if days >= settings["inactive_days"]:
            labels.append("Inactive")
        elif days >= settings["risk_days"]:
            labels.append("At risk")
        if len(dates) > 1 and days > 2 * (dates[-1] - dates[0]) / DAY / (
            len(dates) - 1
        ):
            labels.append("Slowing")
        c.update(
            first=day(dates[0]),
            last=day(dates[-1]),
            frequency=n,
            recency=days,
            segments=labels,
        )
        segments.update(labels)
    pairs = Counter(
        " + ".join(pair)
        for b in baskets.values()
        for pair in combinations(sorted(b), 2)
    )
    return list(customers.values()), dict(segments), dict(pairs.most_common(20))


def period(data, start, end, reference=None):
    payments, refunds, records = data
    total = empty()
    campaigns = defaultdict(empty)
    daily = defaultdict(empty)
    products = Counter()
    failures = Counter()
    evidence = []

    def targets(t, c):
        return total, campaigns[c], daily[day(t)]

    for p in payments.values():
        if reference and p["reference"] != reference:
            continue
        seen = False
        if start <= p["at"] < end:
            seen = True
            for target in targets(p["at"], p["campaign"]):
                target["attempts"] += 1
                target["captures"] += int(p["collected"])
                target["failed"] += int(p["status"] == "failed")
            if p["status"] == "failed":
                failures[
                    (p["category"] or "Unknown") + " · " + (p["method"] or "unknown")
                ] += 1
        if p["collected"] and start <= p["captured_at"] < end:
            seen = True
            for target in targets(p["captured_at"], p["campaign"]):
                target["gross"] += p["amount"]
            if p["product"]:
                products[p["product"]] += p["amount"]
        if seen:
            evidence.append(p["id"])
    for r in refunds:
        p = payments.get(r["payment"], {})
        if reference and p.get("reference") != reference:
            continue
        if r["status"] == "processed" and start <= r["at"] < end:
            for target in targets(r["at"], p.get("campaign", "Unattributed")):
                target["refunds"] += r["amount"]
            evidence.append(r["id"])
    groups = defaultdict(list)
    if not reference:
        for record in records:
            dt = record.data.get("date")
            if dt and day(start) <= dt <= day(end - 1):
                groups[record.data.get("campaign") or "Unattributed"].append(record)
                evidence.append(record.id)
        for campaign, group in groups.items():
            m = metrics(group)
            campaigns[campaign].update(
                {
                    k: m[k]
                    for k in ["spend", "impressions", "clicks", "sessions", "leads"]
                    if k in m
                }
            )
            campaigns[campaign]["email_clicks"] = sum(
                x.data.get("clicks", 0)
                for x in group
                if x.data.get("channel") == "Email"
            )
            campaigns[campaign]["ad_clicks"] = sum(
                x.data.get("clicks", 0)
                for x in group
                if x.data.get("channel") != "Email"
            )
    return dict(
        total=finish(total),
        campaigns=[dict(campaign=k, **finish(v)) for k, v in campaigns.items()],
        trends=[dict(date=k, **finish(daily[k])) for k in sorted(daily)],
        products=dict(products),
        failures=dict(failures),
        evidence=evidence,
    )


def report(db, w, days, currency, model, settings):
    now = int(time.time()) + 1
    start = now - now % DAY - (days - 1) * DAY
    data = ledger(db, w, currency, model)
    customers, segments, pairs = profiles(*data[:2], settings, now)
    purchased = {c["customer"] for c in customers}
    engaged = Counter()
    promoted = set()
    for record in data[2]:
        d = record.data
        if not day(start) <= d.get("date", "") <= day(now):
            continue
        if d.get("customer_ref") and d["customer_ref"] not in purchased:
            engaged[d["customer_ref"]] += d.get("clicks", 0)
        if d.get("product") and d.get("spend"):
            promoted.add(d["product"])
    unconverted = [
        dict(customer=k, clicks=v)
        for k, v in engaged.items()
        if v >= settings["engagement_clicks"]
    ]
    responses = Counter(
        (p["campaign"], seg)
        for c in customers
        for seg in c["segments"]
        for p in c["history"]
        if start <= p["captured_at"] < now
    )
    current = period(data, start, now)
    current["no_recorded_spend"] = [k for k in current["products"] if k not in promoted]
    previous = period(data, start - days * DAY, now - days * DAY)
    return dict(
        start=start,
        end=now,
        current=current,
        previous=previous,
        unconverted=unconverted,
        responses=[
            dict(campaign=k[0], segment=k[1], captures=v) for k, v in responses.items()
        ],
        segments=segments,
        pairs=pairs,
        customers=customers,
        transactions=[p for p in data[0].values() if start <= p["at"] < now],
        refunds=[r for r in data[1] if start <= r["at"] < now],
        currency=currency,
        model=model,
    )


def investigate(db, w, report, question, infer):
    cur, prev = report["current"], report["previous"]
    a, b = cur["total"], prev["total"]

    def marketing(s):
        before = {x["campaign"]: x for x in prev["campaigns"]}
        declines = []
        present = {x["campaign"] for x in cur["campaigns"]}
        for name, x in before.items():
            if name not in present and x["net"] > 0:
                declines.append(dict(campaign=name, change=-x["net"], spend=None))
        for x in cur["campaigns"]:
            diff = x["net"] - before.get(x["campaign"], empty())["net"]
            if diff < 0 or (x.get("spend") and not x["captures"]):
                declines.append(
                    dict(campaign=x["campaign"], change=diff, spend=x.get("spend"))
                )
        return {**s, "marketing": sorted(declines, key=lambda x: x["change"])[:10]}

    def payment(s):
        return {
            **s,
            "payment": dict(
                change=a["net"] - b["net"],
                current=a,
                previous=b,
                failures=cur["failures"],
            ),
        }

    def customer(s):
        return {**s, "customer": report["segments"]}

    def product(s):
        return {
            **s,
            "product": sorted(cur["products"].items(), key=lambda x: -x[1])[:10],
            "pairs": report["pairs"],
            "no_recorded_spend": cur["no_recorded_spend"],
        }

    def verify(s):
        payments, refunds, _ = ledger(db, w, report["currency"], report["model"])
        for bucket, lo, hi in [
            (cur, report["start"], report["end"]),
            (
                prev,
                report["start"]
                - (report["end"] - report["start"] + DAY - 1) // DAY * DAY,
                report["start"],
            ),
        ]:
            # For the partial last day use the same cutoff as the current window.
            if bucket is prev:
                hi = lo + report["end"] - report["start"]
            gross = sum(
                p["amount"]
                for p in payments.values()
                if p["collected"] and lo <= p["captured_at"] < hi
            )
            returned = sum(
                r["amount"]
                for r in refunds
                if r["status"] == "processed" and lo <= r["at"] < hi
            )
            if (gross, returned, gross - returned) != (
                bucket["total"]["gross"],
                bucket["total"]["refunds"],
                bucket["total"]["net"],
            ):
                raise ValueError("Ledger changed. Refresh and retry.")
        return {**s, "evidence": cur["evidence"][:30] + prev["evidence"][:30]}

    def decide(s):
        # Only numeric aggregates go to the model. Merchant labels and records stay local.
        facts = dict(
            current=a,
            previous=b,
            segments=s["customer"],
            declining_or_unconverted=len(s["marketing"]),
            largest_campaign_changes=[x["change"] for x in s["marketing"]],
            products_without_recorded_spend=len(s["no_recorded_spend"]),
            engaged_without_purchase=len(report["unconverted"]),
            product_totals=[v for _, v in s["product"]],
            currency=report["currency"],
            model=report["model"],
            failure_categories=Counter(),
        )
        for label, n in cur["failures"].items():
            facts["failure_categories"][label.split(" · ")[0]] += n
        result = infer(
            "Return JSON a (answer comparing periods, magnitude and limitations), b (prioritized next action, expected impact and risks or requested draft copy). Amounts in currency subunits. Associations are not causal. Never claim execution. Use only these aggregates: "
            + json.dumps(facts)
            + " Merchant question: "
            + question
        )
        if not all(
            isinstance(result.get(k), str) and result[k].strip() for k in ("a", "b")
        ):
            raise ValueError("Empty model response")
        return {
            **s,
            "answer": result["a"],
            "recommendation": result["b"],
            "basis": "Observed associations only. No incremental lift established.",
        }

    graph = StateGraph(dict)
    last = START
    for fn in (marketing, payment, customer, product, verify, decide):
        graph.add_node(fn.__name__, fn)
        graph.add_edge(last, fn.__name__)
        last = fn.__name__
    graph.add_edge(last, END)
    return graph.compile().invoke({})
