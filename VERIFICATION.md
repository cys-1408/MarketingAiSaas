# Verification record

## Results

| Check | Observed result |
|---|---|
| Python test suite | 23 passed. Includes five controlled provider responses, a denied grant, authorization boundaries, data expiry, follow-up isolation and evaluation. |
| Frontend | TypeScript and Vite production builds passed. Desktop, mobile and dark views were captured with an empty workspace. |
| Production schema | Alembic applied through f3ce8ddd6aa5 on PostgreSQL. Local migration check found no missing operations. |
| Compose | API, worker, PostgreSQL, Redis, Qdrant and Neo4j ran together. The worker had zero restarts on the final image. |
| Restart recovery | With the worker stopped, Redis reported one queued source. After startup, review, remapping, publication and retrieval completed. |
| Indexes and deletion | One source record produced one vector and nine graph entities on the final check. Expiration removed the vector, workspace graph nodes, source and report. |
| Browser workflow | Registered, mapped an ambiguous column, confirmed the Email building displayed the imported conversion rate and ROAS, downloaded CSV, investigated feedback, opened graph and signed out. |
| Local inference | Loopback HTTPS with certificate validation, llama3.2:1b pairing, bounded model choice, token reporting, two cited draft variants and connector revocation passed. |
| Local data | One existing local account and workspace retained with zero imported sources. Disposable load project and test volumes removed. |

## HTTPS and private hosting

The Caddy gateway, API, worker, PostgreSQL, Redis, Neo4j and Qdrant ran together on loopback. The rebuilt private profile rejected missing registration codes and accepted an email-bound code over HTTPS. Local SMTP fixtures exercised implicit TLS and STARTTLS, password reset and session invalidation. The production frontend build passed.

| Concurrent users | Requests passed | Requests/s | Median ms | p95 ms |
|---|---|---|---|---|
| 1 | 15/15 | 17.85 | 38.9 | 183.2 |
| 4 | 60/60 | 25.76 | 135.0 | 300.0 |
| 8 | 120/120 | 28.78 | 247.9 | 419.4 |

The [second run](load-results.json) exercised state, records, analytics, graph and search after publishing 240 rows in 40.81 seconds. The [first run](load-baseline.json) recorded 662.7 ms p95 at eight users and faster ingestion. Background workloads differed. These short tests do not establish a sustained capacity or isolate the effects of code changes. The registration restriction was tested separately after the timed run.

## Windows desktop checks

The launcher started Ollama from a stopped state, rebuilt the UI, served the local app and detected a second launch. A direct structured inference request returned a valid choice and token counts using llama3.2:1b. The machine already had uv, Node, Ollama and model weights. First-time system package installation and model downloads were not tested on a blank PC.

Browser checks on an isolated SQLite database covered registration, workspace details, uploading a CSV, deferred upload, page reload, AI status and desktop and phone layouts. [Desktop](previews/landing.png) and [mobile](previews/landing-mobile.png) previews show the public entry screen.

## Scope

This verifies the local stack on one machine. External provider accounts, real mailbox delivery, public hosting and production-scale performance have not been certified. Test inputs are isolated from normal sign-up. Reproduction steps are in [TESTING.md](TESTING.md).
