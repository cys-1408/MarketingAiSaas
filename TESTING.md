# Verification

Run these commands with a configured Python environment and Node dependencies.

~~~powershell
.venv/Scripts/python -m pytest -q
npm.cmd test
npm.cmd run build
docker compose config --quiet
~~~

The automated suite uses a disposable SQLite database. It exercises login and session revocation, role enforcement, cross-workspace access, upload mapping, deduplication, deletion, malformed data, parser support, catalog queries, retrieval, graph evidence, experiments, evaluation, follow-ups, connector pairing and revocation, MCP tool registration, provider fixtures and retention. Frontend checks cover TypeScript and the production build.

## Isolated Docker check

Use a fresh project named copilot-verify only for automated checks. It creates test accounts and records. Keep port 8200 free. Start Docker Desktop first.

~~~powershell
docker compose -p copilot-verify build api
docker compose -p copilot-verify up -d --wait --wait-timeout 240
docker compose -p copilot-verify ps
Get-Content -Raw verify_stack.py | docker compose -p copilot-verify exec -T -e VERIFY_DISPOSABLE_STACK=1 api python -
~~~

verify_stack.py uses the application inside the API container with independent PostgreSQL, Redis, Neo4j, Qdrant and worker containers. It checks registration, isolation, an ambiguous file, mapping confirmation, all processing stages, metrics, evidence search, graph nodes, an investigation and a report. The retention check advances only the disposable workspace's maintenance clock. It asserts that both external indexes and the source and report have been cleared.

For restart recovery stop only the verification worker before launching the script. While the script waits, use a second terminal to check the queue and restart the worker within three minutes.

~~~powershell
docker compose -p copilot-verify exec -T redis redis-cli LLEN ingest
docker compose -p copilot-verify start worker
~~~

## HTTPS and Ollama

With the disposable project running and llama3.2:1b available on the host, run the optional HTTPS check. The script creates a short-lived TLS certificate and a loopback-only forwarding server in its process. It creates a new test account through the published API, runs ingestion, pairs the companion, checks model selection and token accounting, requests two drafts and revokes the pairing. No operating system trust store is modified.

~~~powershell
.venv/Scripts/python verify_https.py
~~~

The separate check_ollama.py script uses an existing test account with CHECK_EMAIL, CHECK_WORKSPACE and CHECK_PRODUCT. It replaces the workspace pairing and requires approved product and brand records. Use only an isolated test workspace.

## Browser regression

1. Register a unique test account. Confirm that no campaign figures appear before upload.
2. Check the 3D view at 1440 × 900 and 390 × 844. Select a building, change theme, zoom, rotate and reset. Check the mobile campaign hub control.
3. Upload a disposable CSV containing campaign, channel, spend, clicks, purchases, sales and feedback. Map sales to revenue. Confirm that the selected channel matches the input and that ROAS equals revenue divided by spend.
4. Generate and download a CSV. Ask about customer concerns. Open a citation and the graph. Sign out.
5. After testing, remove only the isolated verification project and its temporary volumes.

~~~powershell
docker compose -p copilot-verify down --volumes
~~~

Live provider grants, public TLS, SMTP delivery, representative scale and backup restoration must be validated separately.


## Short HTTPS load check

Use a fresh checkout configured with configure.py, default loopback ports and no live credentials. Reserve project marketing-loadcheck exclusively for this test. Stop conflicting projects first. The final command deletes the disposable dataset and certificates.

~~~powershell
$dc = @('compose','-p','marketing-loadcheck','-f','compose.yaml','-f','compose.edge.yaml')
docker @dc build api
docker @dc up -d --wait --no-build --wait-timeout 300
.venv/Scripts/python load_check.py
docker @dc down --volumes
~~~

The test validates Caddy's local certificate, HSTS, the metrics block, authenticated membership, ingestion and response contents. It makes 15 requests per user in each wave. Use a fresh project per run to avoid accumulating test imports. Results overwrite load-results.json. No provider API or external AI traffic is generated.
