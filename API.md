# HTTP and MCP reference

Start the server and open [Swagger UI](http://127.0.0.1:8100/docs) or the [OpenAPI schema](http://127.0.0.1:8100/openapi.json). Prefix the routes below with /api/v1. Send X-Copilot with value 1 on browser writes, preserve session cookies and use JSON except for file upload. The bridge uses bearer authorization after pairing. Replace W with a workspace ID from GET /me.

| Method and route | Input and result |
|---|---|
| POST /auth/register | email, password of at least ten characters, name and workspace. Returns workspace ID and sets session. |
| POST /auth/login, /auth/logout | Login uses email and password. Logout accepts an empty object and revokes existing sessions. |
| POST /auth/forgot, /auth/reset | Email for recovery. Email, code and new password for reset. |
| GET /me | Profile, authorized spaces, mapping fields, stage names and roles. |
| POST /workspaces | name to create or invite to redeem. |
| GET /W/state | Source status, administration by role, latest 100 workflow records per collection and connector status. |
| GET /W/records?offset=0&limit=2000 | Published canonical records. Page by offset until a short page. |
| GET /W/campaigns, /W/feedback | Campaigns grouped by attribution with optional channel. Feedback supports topic, offset and limit. |
| GET /W/graph | Relationship arrays with two endpoint labels, kind and record ID. |
| POST /W/upload | Multipart file field named file. Returns a source ID before asynchronous completion. |
| POST /W/sources/ID/ACTION | cancel, delete, approve or retry. Retry accepts rules mapping input columns to canonical names. Empty targets are omitted. |
| POST /W/analytics | Optional start, end, campaign, product, channel, segment and source. Returns overall, campaign and channel measures. |
| POST /W/search | query and optional campaign. Returns up to five records. |
| POST /W/chat | question, filters and optional parent investigation ID and requestId. Returns text stream. Read history and citations from state. |
| POST /W/actions/ACTION | See action names below. |
| POST /W/integrations/ACTION | Pass provider for every action. For connect include account, token and optional boolean schedule. Google Analytics also supports oauth with account. Other actions are sync and disconnect. |
| GET /oauth/google | Authorization callback using code and signed state. |
| POST /bridge/pair, /bridge/poll, /bridge/result/ID | Companion protocol for one-time exchange, health and task delivery, then structured model output. |

## Action bodies

- experiments accepts name, campaign, hypothesis, control, variant, metric, guardrails, duration, audience, sample_size, stopping_rule and success_criteria. results accepts experiment ID in experiment and observed control, variant, sample_size, status and notes.
- reports accepts type and filters. Supported types match Reports in the UI. CSV and PDF exports run in the browser.
- generate accepts product, type, campaign, channel, segment, guidelines and objective. drafts accepts body and type. feedback accepts chat id and boolean value.
- evaluate takes query, ids of relevant published records, optional intent and expected numeric values by metric key. review_score accepts an evaluation id and boolean supported for a human faithfulness rating. The optional abstain boolean checks whether the investigation declined for missing evidence.
- invite takes email and role. role takes membership id and role. settings takes name, organization, profile and retention.
- pair, revoke and cancel use empty objects. Cancel requires the original requestId and only marks the matching caller’s inference request canceled. Already running local generation may continue until it returns or times out.

Use 401 to trigger sign-in, 403 for permission failures, 409 for conflicts, 422 for invalid input, 429 for limits and 503 for missing configuration. A successful upload response only means registration. Inspect status for Review, Ready, Cancelled or Failed.

## MCP

Run .venv/Scripts/python mcp_server.py through an MCP stdio client. Set COPILOT_URL, COPILOT_WORKSPACE, COPILOT_EMAIL and COPILOT_PASSWORD in the private client environment. Use a dedicated viewer account. Tools are analytics(campaign, channel, start, end) and evidence(query, campaign). The companion and MCP server are separate processes.

