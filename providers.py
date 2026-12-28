import json, datetime as dt, httpx
from cryptography.fernet import Fernet
from fastapi import BackgroundTasks, HTTPException
from db import *


def ga4(account, token, start, end):
    data = []
    names = ["date", "sessionCampaignName", "sessionDefaultChannelGroup", "sessionCampaignId"]
    metrics = ["sessions", "ecommercePurchases", "purchaseRevenue"]
    with httpx.Client(timeout=25) as client:
        for page in range(11):
            for retry in range(3):
                r = client.post(
                    f"https://analyticsdata.googleapis.com/v1beta/properties/{account}:runReport",
                    headers={"Authorization": "Bearer " + token},
                    json=dict(
                        dateRanges=[dict(startDate=start, endDate=end)],
                        dimensions=[dict(name=k) for k in names],
                        metrics=[dict(name=k) for k in metrics],
                        limit="1000",
                        offset=str(page * 1000),
                    ),
                )
                if r.status_code not in [429, 500, 502, 503]:
                    break
                time.sleep(2**retry)
            r.raise_for_status()
            body = r.json()
            if body.get("rowCount", 0) > 10000:
                raise ValueError("Import exceeds 10,000 records")
            for a in body.get("rows", []):
                date, campaign, channel, ga4_id = [x["value"] for x in a["dimensionValues"]]
                sessions, purchases, revenue = [x["value"] for x in a["metricValues"]]
                data.append(
                    dict(
                        date=dt.date.fromisoformat(date).isoformat(),
                        campaign=campaign,
                        channel=channel,
                        sessions=sessions,
                        purchases=purchases,
                        revenue=revenue,
                        attribution="GA4 session acquisition",
                        ga4_campaign_id=ga4_id,
                    )
                )
            if len(data) >= body.get("rowCount", 0):
                break
    return data


from adapters import scopes, google_ads, meta_ads, mailchimp, hubspot

providers = {
    "Google Analytics": ga4,
    "Google Ads": google_ads,
    "Meta Ads": meta_ads,
    "Mailchimp": mailchimp,
    "HubSpot": hubspot,
}


def connection(db, w, provider):
    return next(
        (c for c in rows(db, Integration, w) if c.data.get("provider") == provider),
        None,
    )


from fastapi.responses import RedirectResponse
from urllib.parse import urlencode
from itsdangerous import URLSafeTimedSerializer, BadData

SCOPE = "https://www.googleapis.com/auth/analytics.readonly"


def configured():
    return all(
        os.getenv(k)
        for k in [
            "GOOGLE_CLIENT_ID",
            "GOOGLE_CLIENT_SECRET",
            "TOKEN_KEY",
            "PUBLIC_URL",
            "SESSION_KEY",
        ]
    )


def callback():
    return os.environ["PUBLIC_URL"].rstrip("/") + "/api/v1/oauth/google"


def oauth(**fields):
    response = httpx.post(
        "https://oauth2.googleapis.com/token",
        data=dict(
            client_id=os.environ["GOOGLE_CLIENT_ID"],
            client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
            **fields,
        ),
        timeout=18,
    )
    response.raise_for_status()
    return response.json()


def box():
    return Fernet(os.environ["TOKEN_KEY"].encode())


def store_connection(db, w, account, credentials, u, provider="Google Analytics"):
    a = connection(db, w, provider)
    if not a:
        a = Integration(w=w, data={})
        db.add(a)
    cursor = a.data.get("through") if a.data.get("account") == account else None
    a.secret = box().encrypt(json.dumps(credentials).encode()).decode()
    a.data = dict(
        account=account,
        provider=provider,
        scope=credentials.get("scope", scopes[provider] + " required"),
        through=cursor,
        owner=u.id,
        automatic=bool(credentials.get("refresh_token") or credentials.get("schedule")),
        last=a.data.get("last") if cursor else None,
        records=a.data.get("records") if cursor else None,
    )
    db.flush()
    return a


def sync(db, a, u, bg, upload, audit):
    w = a.w
    end = dt.date.today() - dt.timedelta(days=1)
    start = (
        dt.date.fromisoformat(a.data["through"]) + dt.timedelta(days=1)
        if a.data.get("through")
        else end - dt.timedelta(days=29)
    )
    if start > end and a.data.get("last"):
        if a.data.get("automatic"):
            a.data = {**a.data, "next": time.time() + 86400}
        db.commit()
        return {**a.data, "current": True}
    try:
        credentials = json.loads(box().decrypt(a.secret.encode()))
        if credentials.get("refresh_token"):
            credentials = oauth(
                grant_type="refresh_token", refresh_token=credentials["refresh_token"]
            )
        records = providers[a.data["provider"]](
            a.data["account"],
            credentials["access_token"],
            start.isoformat(),
            end.isoformat(),
        )
        if len(records) > 10000:
            raise ValueError("Import exceeds 10,000 rows")
        source = (
            upload(
                db,
                w,
                u,
                f"{a.data['provider']}-{end}.json",
                json.dumps(records).encode(),
                bg,
            )
            if records
            else None
        )
        a.data = {
            **a.data,
            "through": end.isoformat(),
            "last": time.time(),
            "source": source,
            "records": len(records),
            "error": None,
        }
    except (httpx.HTTPError, ValueError, KeyError, TypeError, HTTPException) as e:
        detail = (
            e.detail
            if isinstance(e, HTTPException)
            else str(e)
            if type(e) == ValueError
            else "Provider request failed. Check credentials, permissions and response format."
        )
        a.data = {**a.data, "error": str(detail)[:200]}
    if a.data["automatic"]:
        a.data = {
            **a.data,
            "next": time.time() + (3600 if a.data.get("error") else 86400),
        }
    add(db, Sync, w, **a.data)
    audit(db, w, u, a.data["provider"] + " import")
    return a.data


def register(api, USER, DB, role, roles, upload, audit, check):
    @api.get("/oauth/google")
    def google(code: str, state: str, bg: BackgroundTasks, u=USER, db=DB):
        check(configured())
        try:
            w, owner, account = URLSafeTimedSerializer(
                os.environ["SESSION_KEY"], salt="ga"
            ).loads(state, max_age=600)
        except BadData:
            raise HTTPException(400, "Expired authorization request")
        check(owner == u.id)
        role(db, w, u, roles[:2])
        try:
            credentials = oauth(
                code=code, redirect_uri=callback(), grant_type="authorization_code"
            )
        except httpx.HTTPError:
            raise HTTPException(422, "Google authorization failed")
        check(SCOPE in credentials.get("scope", "").split(), "Read scope missing")
        a = store_connection(db, w, account, credentials, u)
        sync(db, a, u, bg, upload, audit)
        db.commit()
        return RedirectResponse("/#/integrations", 303)

    @api.post("/{w}/integrations/{action}")
    def integration(w: str, action: str, p: dict, bg: BackgroundTasks, u=USER, db=DB):
        role(db, w, u, roles[:2])
        provider = p.get("provider", "Google Analytics")
        check(
            isinstance(provider, str) and provider in providers, "Unknown provider", 422
        )
        a = connection(db, w, provider)
        if action == "disconnect":
            check(a)
            db.delete(a)
            audit(db, w, u, action)
            return {}
        check(os.getenv("TOKEN_KEY"), "Configure TOKEN_KEY on the server", 503)
        if action in ["connect", "oauth"]:
            account = p.get("account", "")
            check(
                isinstance(account, str)
                and (account.isdigit() if provider != "Mailchimp" else bool(account)),
                "Check your account ID or Mailchimp server prefix",
                422,
            )
            if action == "oauth":
                check(provider == "Google Analytics")
                check(configured(), "Configure Google OAuth credentials first", 503)
                state = URLSafeTimedSerializer(
                    os.environ["SESSION_KEY"], salt="ga"
                ).dumps([w, u.id, account])
                return {
                    "url": "https://accounts.google.com/o/oauth2/v2/auth?"
                    + urlencode(
                        dict(
                            client_id=os.environ["GOOGLE_CLIENT_ID"],
                            redirect_uri=callback(),
                            state=state,
                            response_type="code",
                            scope=SCOPE,
                            access_type="offline",
                            prompt="consent",
                        )
                    )
                }
            check(p.get("token"), "Access token required", 422)
            a = store_connection(
                db,
                w,
                account,
                dict(access_token=p["token"], schedule=p.get("schedule") is True),
                u,
                provider,
            )
        check(a and action in ["sync", "connect"])
        if action == "connect" and a.data.get("through") == str(
            dt.date.today() - dt.timedelta(days=1)
        ):
            a.data = {
                **a.data,
                "next": time.time() + 86400 if a.data.get("automatic") else None,
            }
            audit(db, w, u, "Updated credentials for " + provider)
            return {**a.data, "current": True}
        result = sync(db, a, u, bg, upload, audit)
        db.commit()
        return result
