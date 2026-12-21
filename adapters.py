"""Read-only imports. Never follow a provider-supplied URL with credentials."""

import os, re, time, json, httpx
from collections import Counter
from datetime import date, timedelta

scopes = {
    "Google Analytics": "analytics.readonly",
    "Google Ads": "adwords",
    "Meta Ads": "ads_read",
    "Mailchimp": "campaign reports",
    "HubSpot": "crm.objects.contacts.read",
}


def request(url, token, *, body=None, params=None, extra=None):
    headers = {"Authorization": "Bearer " + token, **(extra or {})}
    for attempt in range(3):
        try:
            r = httpx.request(
                "POST" if body else "GET",
                url,
                params=params,
                json=body,
                headers=headers,
                timeout=25,
                follow_redirects=False,
            )
        except httpx.TransportError:
            if attempt == 2:
                raise ValueError("Provider network timeout")
            time.sleep(2**attempt)
            continue
        if r.status_code in [429, 500, 502, 503, 504] and attempt < 2:
            delay = r.headers.get("retry-after", "")
            time.sleep(min(int(delay), 8) if delay.isdigit() else 2**attempt)
            continue
        if not r.is_success:
            raise ValueError(
                f"Provider returned HTTP {r.status_code}. Check account, access, scope and quota."
            )
        return r.json()
    raise ValueError("Provider unavailable")


def span(start, end):
    s = date.fromisoformat(start)
    e = date.fromisoformat(end)
    if s > e:
        raise ValueError("Invalid date window")
    return s, e + timedelta(days=1)


def google_ads(account, token, start, end):
    span(start, end)
    if not account.isdigit():
        raise ValueError("Numeric Google Ads customer ID required")
    key = os.getenv("GOOGLE_ADS_DEVELOPER_TOKEN")
    if not key:
        raise ValueError("Configure GOOGLE_ADS_DEVELOPER_TOKEN")
    headers = {"developer-token": key}
    if os.getenv("GOOGLE_ADS_LOGIN_CUSTOMER_ID"):
        headers["login-customer-id"] = os.environ["GOOGLE_ADS_LOGIN_CUSTOMER_ID"]
    query = f"SELECT campaign.id, campaign.name, campaign.advertising_channel_type, segments.date, metrics.impressions, metrics.clicks, metrics.cost_micros FROM campaign WHERE segments.date BETWEEN '{start}' AND '{end}'"
    body = {"query": query}
    response = request(
        f"https://googleads.googleapis.com/v26/customers/{account}/googleAds:search",
        token,
        body=body,
        extra=headers,
    )
    if response.get("nextPageToken"):
        raise ValueError("Google Ads import exceeds 10,000 records")
    channels = {
        "SEARCH": "Paid search",
        "DISPLAY": "Display",
        "VIDEO": "Video",
        "SHOPPING": "Shopping",
    }
    rows = []
    for row in response.get("results", []):
        c = row["campaign"]
        m = row["metrics"]
        rows.append(
            dict(
                date=row["segments"]["date"],
                campaign=c["name"],
                channel=channels.get(c.get("advertisingChannelType"), "Google Ads"),
                spend=int(m.get("costMicros", 0)) / 1e6,
                clicks=int(m.get("clicks", 0)),
                impressions=int(m.get("impressions", 0)),
                attribution="Google Ads · " + str(c["id"]),
            )
        )
    return rows


def meta_ads(account, token, start, end):
    span(start, end)
    if not account.isdigit():
        raise ValueError("Numeric Meta ad account ID required")
    params = dict(
        fields="campaign_id,campaign_name,date_start,spend,impressions,clicks",
        level="campaign",
        time_increment=1,
        time_range=json.dumps({"since": start, "until": end}),
        limit=500,
    )
    rows = []
    for _ in range(100):
        r = request(
            f"https://graph.facebook.com/v27.0/act_{account}/insights",
            token,
            params=params,
        )
        for x in r["data"]:
            rows.append(
                dict(
                    campaign=x["campaign_name"],
                    channel="Social media",
                    date=x["date_start"],
                    spend=x["spend"],
                    clicks=x["clicks"],
                    impressions=x["impressions"],
                    attribution="Meta Ads · " + x["campaign_id"],
                )
            )
        if not r.get("paging", {}).get("next"):
            return rows
        params["after"] = r["paging"]["cursors"]["after"]
    raise ValueError("Meta pagination limit reached")


def mailchimp(account, token, start, end):
    if not re.fullmatch("us[0-9]{1,3}", account):
        raise ValueError("Use your Mailchimp server prefix, e.g. us1")
    span(start, end)
    rows = []
    for _ in range(100):
        result = request(
            f"https://{account}.api.mailchimp.com/3.0/reports",
            token,
            params=dict(
                count=500,
                offset=len(rows),
                since_send_time=start + "T00:00:00Z",
                until_send_time=end + "T23:59:59Z",
            ),
        )
        for r in result["reports"]:
            record = dict(
                campaign=r["campaign_title"] or r["id"],
                date=r["send_time"][:10],
                channel="Email",
                clicks=r["clicks"]["clicks_total"],
                attribution="Mailchimp · send cohort " + r["id"],
            )
            for field, key in [
                ("revenue", "total_revenue"),
                ("purchases", "total_orders"),
            ]:
                value = (r.get("ecommerce") or {}).get(key)
                if value is not None:
                    record[field] = value
            rows.append(record)
        if len(rows) >= result["total_items"]:
            return rows
        if not result["reports"]:
            break
    raise ValueError("Mailchimp returned an incomplete page")


def hubspot(account, token, start, end):
    # Counts created contacts per day. Contact properties are not retained.
    s, e = span(start, end)
    millis = lambda day: str((day - date(1970, 1, 1)).days * 86400000)
    body = dict(
        filterGroups=[
            dict(
                filters=[
                    dict(propertyName="createdate", operator=op, value=millis(day))
                    for op, day in [("GTE", s), ("LT", e)]
                ]
            )
        ],
        properties=["createdate"],
        limit=200,
    )
    counts = Counter()
    for _ in range(50):
        page = request(
            "https://api.hubapi.com/crm/objects/2026-09/contacts/search",
            token,
            body=body,
        )
        if page["total"] > 10000:
            raise ValueError("CRM search exceeds the 10,000 contact limit")
        for r in page["results"]:
            counts[r["properties"]["createdate"][:10]] += 1
        next_page = page.get("paging", {}).get("next")
        if not next_page:
            return [
                dict(
                    date=k,
                    leads=v,
                    attribution="HubSpot · contact creation, not qualified leads",
                )
                for k, v in counts.items()
            ]
        body["after"] = int(next_page["after"])
        time.sleep(0.22)
    raise ValueError("HubSpot pagination limit reached")
