"""Narrow provider operations. No model-generated URLs, arbitrary endpoints or spending."""

import hashlib
import html
import json
import re
import time
from datetime import datetime, timezone

import httpx
from fastapi import HTTPException
from pydantic import EmailStr, TypeAdapter, ValidationError

import payments as rp
from db import Action, PaymentLink
from providers import box, connection

FIELDS = {
    "order": "amount description",
    "link": "amount description expiry",
    "fetch": "link_id",
    "update": "link_id expiry",
    "cancel": "link_id",
    "resend": "link_id medium",
    "draft": "audience subject sender reply_to content",
    "send": "draft_id",
    "schedule": "draft_id schedule_at",
    "report": "draft_id",
    "task": "contact content due",
    "reminder": "contact content due",
    "interaction": "contact content",
    "update_contact": "contact property value",
    "add_to_list": "list_id contacts",
    "ad_proposal": "platform campaign content",
}
TAGS = "campaign product customer_ref first_touch last_touch utm_source utm_medium utm_campaign ga4_campaign_id campaign_id".split()


def require(ok, message):
    if not ok:
        raise HTTPException(422, message)


def provider(kind):
    if kind in ("order", "link", "fetch", "update", "cancel", "resend"):
        return "Razorpay"
    if kind in ("draft", "send", "schedule", "report"):
        return "Mailchimp"
    if kind == "ad_proposal":
        return "Internal"
    return "HubSpot"


def validate(db, w, kind, p, policy):
    require(kind in FIELDS and isinstance(p, dict), "Unknown action")
    required = FIELDS[kind].split()
    allowed = required + (TAGS if kind in ("order", "link") else [])
    require(
        all(k in p for k in required) and all(k in allowed for k in p),
        "Check action fields",
    )
    for k, v in p.items():
        if k in ("amount", "expiry", "due", "schedule_at"):
            require(
                type(v) is int and 0 < v < 10**12,
                "Use integer subunits and Unix seconds",
            )
        else:
            require(
                isinstance(v, str)
                and 0
                < len(v.strip())
                <= (8000 if k in ("content", "contacts") else 200),
                "Check " + k,
            )
            if k != "content":
                require("\n" not in v and "\r" not in v, "Invalid field")
    if "amount" in p:
        require(
            100 <= p["amount"] <= policy["max_amount"], "Amount outside workspace limit"
        )
        if "customer_ref" in p:
            require(
                re.fullmatch(r"[\w-]{1,80}", p["customer_ref"]),
                "Use an opaque customer ID",
            )
    now = time.time()
    if "expiry" in p:
        require(
            now + 60 < p["expiry"] < now + 15552000, "Choose an expiry within 180 days"
        )
    if "link_id" in p:
        require(
            re.fullmatch("plink_[A-Za-z0-9]+", p["link_id"]), "Invalid payment link"
        )
        if kind != "fetch":
            require(
                rp.find(db, PaymentLink, w, p["link_id"]),
                "Fetch this workspace link first",
            )
    if kind == "resend":
        require(p["medium"] in ("sms", "email"), "Select sms or email")
    if kind == "draft":
        require(p["audience"] in policy["audiences"], "Audience is not approved")
        try:
            TypeAdapter(EmailStr).validate_python(p["reply_to"])
        except ValidationError:
            raise HTTPException(422, "Invalid reply address")
    if "draft_id" in p:
        draft = get_draft(db, w, p["draft_id"])
        require(
            draft.data["params"]["audience"] in policy["audiences"],
            "Audience permission revoked",
        )
    if kind == "schedule":
        require(
            p["schedule_at"] > now and p["schedule_at"] % 900 == 0,
            "Schedule a future quarter hour",
        )
    if "due" in p:
        require(p["due"] > now, "Select a future due date")
    if "contact" in p:
        require(re.fullmatch("[0-9]+", p["contact"]), "Invalid CRM ID")
    if kind == "update_contact":
        require(p["property"] in policy["properties"], "Property is not approved")
    if kind == "add_to_list":
        require(
            p["list_id"] in policy["lists"]
            and re.fullmatch(r"[0-9]+(,[0-9]+){0,99}", p["contacts"]),
            "Select an approved list and up to 100 contact IDs",
        )
    if kind == "ad_proposal":
        require(
            p["platform"] in ("Google Ads", "Meta Ads"),
            "Select an advertising platform",
        )


def get_draft(db, w, ref):
    draft = rp.find(db, Action, w, ref)
    require(
        draft and draft.status == "completed" and draft.data["kind"] == "draft",
        "Use a completed draft action ID",
    )
    return draft


def binding(db, w, target):
    if target == "Internal":
        return target
    a = rp.account(db, w) if target == "Razorpay" else connection(db, w, target)
    require(
        a and (target != "Razorpay" or a.status == "connected"),
        "Connect " + target + " first",
    )
    token = a.data["vault"] if target == "Razorpay" else a.secret
    return hashlib.sha256((a.id + token).encode()).hexdigest()


def remote(base, token, method, path, body=None):
    r = httpx.request(
        method,
        base + path,
        json=body,
        headers={"Authorization": "Bearer " + token},
        timeout=20,
    )
    if not r.is_success:
        raise HTTPException(
            502, f"Provider returned HTTP {r.status_code}. Verify provider state."
        )
    return r.json() if r.content else {}


def razorpay(db, w, kind, p, ref):
    keys = rp.credentials(rp.account(db, w))
    if kind in ("order", "link"):
        notes = {k: p[k] for k in TAGS if k in p}
        body = dict(
            amount=p["amount"], currency="INR", notes=dict(merchant_ref=ref, **notes)
        )
        if kind == "order":
            result = rp.request(keys, "POST", "orders", dict(**body, receipt=ref))
            rp.merge(db, w, "order", rp.clean(result))
            return {"id": result["id"], "key_id": keys["key"]}
        result = rp.request(
            keys,
            "POST",
            "payment_links",
            dict(
                **body,
                reference_id=ref,
                description=p["description"],
                expire_by=p["expiry"],
                notify={"sms": False, "email": False},
            ),
        )
    else:
        path = "payment_links/" + p["link_id"]
        if kind == "fetch":
            result = rp.request(keys, "GET", path)
        elif kind == "cancel":
            result = rp.request(keys, "POST", path + "/cancel")
        elif kind == "update":
            result = rp.request(keys, "PATCH", path, {"expire_by": p["expiry"]})
        else:
            rp.request(keys, "POST", path + "/notify_by/" + p["medium"])
            return {"id": p["link_id"], "notification": "requested"}
    link = rp.clean(result)
    rp.merge(db, w, "payment_link", link)
    for payment in result.get("payments") or []:
        pid = payment.get("payment_id")
        if pid and re.fullmatch("pay_[A-Za-z0-9]+", pid):
            item = rp.clean(rp.request(keys, "GET", "payments/" + pid))
            rp.merge(db, w, "payment", dict(item, link_id=link["id"]))
    return {k: link[k] for k in ("id", "short_url", "status", "expire_by") if k in link}


def execute(db, w, a):
    d = a.data
    kind, p, target = d["kind"], d["params"], d["provider"]
    require(
        binding(db, w, target) == d["binding"], "Connection changed. Propose again."
    )
    if target == "Internal":
        return {"id": a.ref, "published": False}
    if target == "Razorpay":
        return razorpay(db, w, kind, p, a.ref)
    c = connection(db, w, target)
    token = json.loads(box().decrypt(c.secret.encode()))["access_token"]
    if target == "Mailchimp":
        prefix = c.data["account"]
        require(re.fullmatch("us[0-9]{1,3}", prefix), "Invalid server prefix")

        def mail(method, path, body=None):
            return remote(
                f"https://{prefix}.api.mailchimp.com/3.0/", token, method, path, body
            )

        if kind == "draft":
            settings = dict(
                subject_line=p["subject"],
                title=p["subject"],
                from_name=p["sender"],
                reply_to=p["reply_to"],
            )
            cid = mail(
                "POST",
                "campaigns",
                dict(
                    type="regular",
                    recipients={"list_id": p["audience"]},
                    settings=settings,
                ),
            )["id"]
            require(re.fullmatch("[a-zA-Z0-9]+", cid), "Invalid provider ID")
            a.data = {**a.data, "external_id": cid}
            db.commit()
            body = "<p>" + html.escape(p["content"]).replace("\n", "<br>") + "</p>"
            path = "campaigns/" + cid + "/content"
            mail("PUT", path, {"html": body})
            return dict(id=cid, checksum=fingerprint(mail("GET", path)["html"]))
        draft = get_draft(db, w, p["draft_id"])
        require(draft.data["binding"] == d["binding"], "Draft account changed")
        cid = draft.data["result"]["id"]
        if kind == "report":
            r = mail("GET", "reports/" + cid)
            return dict(
                id=cid,
                sent=r["emails_sent"],
                clicks=r["clicks"]["clicks_total"],
                opens=r["opens"]["opens_total"],
                bounces=r["bounces"],
                ecommerce=r.get("ecommerce"),
            )
        path = "campaigns/" + cid
        live = mail("GET", path)
        original = draft.data["params"]
        require(
            live["status"] == "save"
            and live["recipients"]["list_id"] == original["audience"]
            and live["settings"]["subject_line"] == original["subject"]
            and live["settings"]["reply_to"] == original["reply_to"]
            and live["settings"]["from_name"] == original["sender"]
            and fingerprint(mail("GET", path + "/content")["html"])
            == draft.data["result"]["checksum"],
            "Draft changed or already sent. Review again.",
        )
        mail(
            "POST",
            path + "/actions/" + kind,
            {
                "schedule_time": datetime.fromtimestamp(
                    p["schedule_at"], timezone.utc
                ).isoformat()
            }
            if kind == "schedule"
            else None,
        )
        return {"id": cid, "requested": kind}

    def crm(method, path, body):
        return remote("https://api.hubapi.com/crm/v3/", token, method, path, body)

    if kind == "add_to_list":
        crm(
            "PUT",
            "lists/" + p["list_id"] + "/memberships/add",
            p["contacts"].split(","),
        )
        return {"id": p["list_id"]}
    if kind == "update_contact":
        return {
            "id": crm(
                "PATCH",
                "objects/contacts/" + p["contact"],
                {"properties": {p["property"]: p["value"]}},
            )["id"]
        }
    note = kind == "interaction"
    props = dict(hs_timestamp=int(p.get("due", time.time()) * 1000))
    if note:
        props.update(hs_note_body=html.escape(p["content"]))
    else:
        props.update(
            hs_task_subject=p["content"][:150],
            hs_task_body=html.escape(p["content"]),
            hs_task_status="NOT_STARTED",
            hs_task_type="TODO",
        )
    assoc = {
        "to": {"id": p["contact"]},
        "types": [
            dict(
                associationCategory="HUBSPOT_DEFINED",
                associationTypeId=202 if note else 204,
            )
        ],
    }
    return {
        "id": crm(
            "POST",
            "objects/" + ("notes" if note else "tasks"),
            dict(properties=props, associations=[assoc]),
        )["id"]
    }


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()
