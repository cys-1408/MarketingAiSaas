# Deployment guide

For the private, self-hosted Docker profile with Caddy and Gmail, follow [Live setup](LIVE_SETUP.md). The standard development profile allows open registration.

Use a dedicated host with Docker Compose, persistent storage and a reverse proxy that terminates HTTPS. The local launcher is sufficient for a classroom presentation.

1. Install Python dependencies using INSTALLATION.md. Run configure.py once on a fresh checkout. Protect .env, set PUBLIC_URL and configure optional SMTP and OAuth values. Keep SESSION_KEY and TOKEN_KEY stable across replicas and restores.
2. Run the following from the project root.

~~~sh
docker compose config --quiet
docker compose build api
docker compose up -d --no-build --wait --wait-timeout 240
docker compose ps
docker compose logs --tail=100 api worker
~~~

3. Forward the public HTTPS origin to 127.0.0.1:8200. Preserve Host and forwarded protocol. Set the proxy body limit slightly above 10 MB, allow 130 seconds for inference and disable buffering for chat. Keep database, vector, graph and queue ports private. Production uses Secure cookies. Direct HTTP is for the development profile.
4. API startup applies the Alembic migration. The worker waits for API readiness. Confirm /openapi.json returns 200. Register two isolated accounts and follow TESTING.md. Run the connector on the customer machine using the HTTPS origin. Never expose its Ollama endpoint.
5. To stop the stack use docker compose down. Named volumes retain SQL, jobs, graph and vectors. Back up persistent volumes and secrets before upgrades and test restore in a separate environment.

## Operating notes

The Google connector uses the Google Analytics Data API runReport endpoint. The first sync imports the previous 30 days through yesterday. Refresh-capable grants schedule daily sync through the worker. Manual access tokens require reconnect when expired. Confirm source publication in Data Sources separately. Local disconnect removes saved credentials. Revoke the original grant in Google to terminate provider access. Avoid logging authorization callback URLs, reset links or bearer credentials.

Structured request events use the application logger. Set METRICS=1 to expose Prometheus metrics at /metrics. Restrict that path at the proxy. Grafana dashboards are not bundled. Monitor queue depth, age of Processing sources, disk use, connector failures and external-index health.

The Docker profile uses shared Redis request counters, a Redis worker heartbeat, a database queue recovery scan and an expiry sweep. Keep the Redis instance dedicated to the deployment. Qdrant 1.20.1 is pinned to match the client. For older populated Qdrant installations follow the provider's supported sequential upgrade procedure or restore into a compatible version first. Apply the catalog migration before processing new imports.

The loopback validation used an isolated project with PostgreSQL, Redis, Qdrant, Neo4j, the API and the worker. It included a temporary HTTPS test gateway for connector checks. For a public release configure a trusted certificate, trusted reverse-proxy addresses and upstream request limits. Verify mailbox ownership, provider access and restore procedures. Review data lifetimes, access privileges, parser isolation and expected traffic. The local TLS test server is strictly for isolated checks.
