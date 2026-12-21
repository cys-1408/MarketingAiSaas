# Platform imports

Connect in Integrations as an owner or administrator. Set TOKEN_KEY with configure.py before the first connection. Store production secrets outside source control. Credentials are encrypted in SQL and omitted from the browser state. The app stores one connection per provider in each workspace.

| Provider | Configuration | Data and limits |
|---|---|---|
| Google Analytics | Numeric GA4 property ID and analytics.readonly. Supply an access token or use the OAuth flow configured in INSTALLATION.md. | Session campaigns and channel groups, sessions, ecommerce purchases and purchase revenue. |
| Google Ads | Customer ID without hyphens, access token with adwords scope and server GOOGLE_ADS_DEVELOPER_TOKEN. Optionally set GOOGLE_ADS_LOGIN_CUSTOMER_ID for a manager account. | Campaign cost in account currency converted from micros, clicks and impressions. Rejects results larger than the import limit. |
| Meta Ads | Numeric ad account ID without act_ and a user or system-user token with ads_read and account access. | Daily campaign spend, impressions and clicks. Uses cursor pagination. |
| Mailchimp | Server prefix such as us1 and an OAuth token with campaign report access. | Total clicks and, where present, connected-store orders and revenue by campaign send date. Later changes to older cohorts require a refreshed export. |
| HubSpot | Portal number and token for that portal with crm.objects.contacts.read. Portal number is a display label. The grant determines the actual account. | Counts contacts by creation day as leads. No individual contact properties are persisted. Counts represent new contacts, not sales-qualified leads. |

First import covers the previous 30 days through yesterday. Later syncs advance from the last imported day. Provider fetch success and publication are distinct. Check Data Sources for validation or indexing failures. Reprocess failed files there. Do not combine exports and provider imports for overlapping periods without reconciliation. Amounts assume a common currency. The dashboard uses dollar formatting and does not convert currencies.

Google Analytics OAuth supports refresh grants. Daily scheduling runs in the worker. For manual tokens reconnect before expiry. Disconnect clears the saved credential. Revoke the grant at the provider separately. The adapter tests use controlled responses. No live provider authorization was available during verification.

## Provider references

- [GA4 reporting](https://developers.google.com/analytics/devguides/reporting/data/v1/rest/v1beta/properties/runReport)
- [Google OAuth for web applications](https://developers.google.com/identity/protocols/oauth2/web-server)
- [Google Ads Search](https://developers.google.com/google-ads/api/reference/rpc/v26/GoogleAdsService/Search?transport=rest)
- [Meta Ads Insights](https://developers.facebook.com/docs/marketing-api/insights/)
- [Mailchimp reports](https://mailchimp.com/developer/marketing/api/reports/list)
- [HubSpot CRM search](https://developers.hubspot.com/docs/api-reference/latest/crm/search-the-crm)
