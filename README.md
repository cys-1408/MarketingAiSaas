# Marketing Intelligence & Merchant Growth Copilot

For the private, self-hosted Docker profile with Caddy and Gmail, follow [Live setup](LIVE_SETUP.md). The standard development profile allows open registration.

A runnable engineering project for investigating campaign performance, tracing source records and designing experiments. React and FastAPI share a single origin. The Windows development profile works without containers.

[Start the application](INSTALLATION.md) · [Use the dashboard](USER_GUIDE.md) · [Architecture](ARCHITECTURE.md) · [API](API.md) · [Tests](TESTING.md) · [Deployment](DEPLOYMENT.md) · [Integrations](INTEGRATIONS.md) · [Verification results](VERIFICATION.md)

## Quick start

On Windows, extract the source archive and double-click **Start Marketing Copilot.cmd**. Leave the launcher open while working. It starts Ollama and opens [Marketing Copilot](http://127.0.0.1:8100). See [Installation](INSTALLATION.md) for first-run requirements.

![Marketing Copilot landing page](previews/landing.png)

Choose **Create workspace**, register and confirm your workspace details. Upload your files now or choose **Upload later** to open the interactive 3D campus. Metrics start empty. The local AI model runs on the same PC.

![Empty workspace](previews/campus.png)

## What is implemented

- [Merchant Growth](MERCHANT_GROWTH.md) adds Razorpay test payments, customer segments, attribution, LangGraph investigations, approved provider actions and intervention measurement.

- Cookie sessions, workspace membership, six access levels, expiring invitation codes, SMTP reset and audit history.
- Live dashboard calculations, date and dimension filters, campaign details, funnel, audience, feedback, source inspection and relationship exploration.
- Upload processing with persisted stages, review decisions, source versions, deduplication, lexical and vector retrieval.
- LangGraph investigations, optional customer-side Ollama, content drafts, experiment observations, CSV and browser PDF reports, and labeled retrieval evaluations.
- GA4, Google Ads, Meta Ads, HubSpot and Mailchimp import adapters, Google Analytics OAuth code flow, token encryption, MCP read tools, Alembic migration and a Compose deployment profile.

## Readiness and boundaries

The six-service Compose stack was run in an isolated project. The checks included a browser import, review, report download, retrieval, graph traversal, worker recovery and deletion. The temporary project is separate from the development profile.

| Area | Current boundary |
|---|---|
| Deployment | The production profile expects an HTTPS reverse proxy. Public DNS, managed TLS, restore drills and load tests are external deployment work. |
| Providers | Five adapters were tested with controlled responses. Live provider and mailbox verification requires authorized credentials. GA4 supports interactive OAuth. The other adapters require a valid token. |
| AI | The assistant calculates facts, retrieves evidence and can ask Ollama to select a supported test. The local model drafts invitations. Search uses feature hashing plus BM25. No hosted fallback. |
| Assurance | Keyword classifiers and copy checks need human review. The evaluation center records human faithfulness judgments separately from automated scores. Local inference cost excludes hardware and energy. |
| Data | Each workspace is a tenant. Roles are enforced by the API. Retention runs in the worker. Source removal leaves existing drafts and report snapshots until their own expiry. |
| Operations | The browser reads all published pages. Use modest datasets until aggregation and load testing have been expanded. No bundled malware scanning, enterprise SSO, managed backups or independent security audit. |

Google and Meta changes stay internal. Mailchimp sending and scheduling require explicit merchant approval. Treat imported documents and model drafts as untrusted. Review [deployment prerequisites](DEPLOYMENT.md) before using real customer information.


## Other views

[Dark theme](previews/dark.png) · [Mobile dashboard](previews/mobile.png)
