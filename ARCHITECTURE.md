# Architecture and trust boundaries

~~~mermaid
flowchart LR
 UI[React • Vite] --> API[FastAPI]
 MCP[MCP stdio] --> API
 GA[Five platform adapters] --> API
 API --> DB[(SQLAlchemy)]
 API --> Jobs[Redis queue]
 Jobs --> Worker[Ingestion worker]
 Worker --> DB
 Worker --> Graph[(Neo4j)]
 Worker --> Vectors[(Qdrant)]
 API --> RAG[LangGraph]
 RAG --> DB
 RAG --> Graph
 RAG --> Vectors
 Agent[Customer connector] -->|Outbound HTTPS polling| API
 Agent -->|Loopback only| Ollama
~~~

## Ownership and persistence

Workspace ID is the tenant key. Session identity is a signed user ID and revision. Logout and password reset increment the revision, invalidating other sessions. Argon2 hashes passwords. Each workspace operation resolves membership and validates the role. Source lookup uses both workspace and object identifiers. The connector is scoped to a workspace through its token digest. The MCP client logs in as a configured user and fixes the workspace in its environment.

The schema lives in db.py and migrations/versions. Memberships link users and workspaces. Original bytes and hashes live in sources. Source versions, jobs, completed stages and mapping reviews have separate histories. The evidence_records table stores one canonical observation or text chunk with line, version, source and workspace. Relationships contain both endpoints, provenance and classification. The catalog migration materializes campaign, segment, product, landing page and message dimensions, campaign_metrics facts, and feedback_items. Campaign identity includes attribution. The catalog joins only published source versions and supports campaign and feedback queries. Roles and permissions are defined in app.py. There is no separate organizational authorization layer.

Experiment results reference experiment IDs in JSON. Chat records store the parent investigation, filters, connector usage, feedback and citations. Draft edits create new entries. Reports copy source rows and definitions for reproducibility. The active view includes only Ready sources and their current versions. Failed reprocessing hides that source until recovery.

## Ingestion and analysis

pipeline.py handles inspection, extraction, deterministic mapping, validation, entity spelling resolution within each file and exact deduplication. The worker checkpoints completion after each step. BackgroundTasks runs locally. Production uses Redis and a separate worker. Queue entries carry workspace and source IDs. The worker checks source scope and claims queued jobs with a conditional update. Queued records are also revisited by the worker. The recovery scan dispatches old queued jobs and marks interrupted processing as failed after an hour for explicit retry. A Redis heartbeat tracks worker health.

Documents split at paragraphs and sentences with a hard limit for long text. Each record has cached terms and a 256-dimensional signed feature hash. BM25 is computed within the selected corpus. Local retrieval uses Python dot products and relational graph links. Configured retrieval uses Qdrant with workspace and allowed record IDs plus Neo4j relationships scoped by workspace and record. Graph visualization reads SQL lineage and attaches current experiment and recommendation links. Derived edges carry an inference label.

search.py compiles a bounded LangGraph sequence for intent, scope, rewriting, planning, retrieval, graph context, analytics, reranking, compression, evidence assembly, selection, verification, guardrails, formatting and feedback initialization. LangChain wraps aggregation and prompt dispatch. The connector requests schema-constrained output. Metrics are calculated independently of the model. Citations are representative records, not an exhaustive ledger of every summand. Use reports for row-level reconciliation.

## Operational limits

SQLite is intended for local use. Browser filtering loads all pages and computes parallel display aggregates. SQL owns source publication, while external indexes are written separately. Production rollout needs failure-recovery testing across services. There is no transactional guarantee spanning SQL, Neo4j and Qdrant. Reprocessing preserves historical versions, and retrievers filter to current IDs. Snapshot data needs its own retention policy.


## Dashboard rendering

district.ts builds a perspective-independent orthographic Three.js scene. Rounded buildings, storefronts, street markings and rooftop channel objects share batched vertex colors. A raycaster handles selections and the labels follow camera projection. campus.tsx reads the same filtered evidence as the chart view. Click-flow indicators are hidden without clicks and under reduced motion. The renderer releases its GPU resources on navigation.
