# Walkthrough

## Explore your marketing workspace

1. Select Create workspace, register and confirm your workspace name. The domain, industry and marketing goal are optional and editable in Settings. Choose Upload files now to open Data Sources, or Upload later to continue with an empty dashboard. No performance data appears until a source is published. The buildings indicate available ways to explore your records.
2. Drag the 3D map to orbit or right-drag to pan. Use the vertical controls for zoom, rotation, focus and reset. Choose a building or its label to inspect the selected records. On mobile open the campaign hub chip to reach Upload and Connect. WebGL-disabled browsers receive a list of clickable destinations.
3. The hub counts all matching records. Email, Social media, Search and Display select channel names by keyword. Storefront selects rows with purchases or revenue. These views can overlap. Gold dots show relative click volume along the paths on supported devices. They are an aggregate visualization, not a live event stream.
4. Use the calendar or filter menu to change scope. Scroll down to see charts and comparisons. Inspect attribution definitions before comparing campaigns. Conversion rate uses purchases divided by clicks. CAC uses spend divided by new customers. A dash means a value is unavailable.
5. Ask Copilot about campaigns you imported. The offline path calculates metrics and retrieves records. A paired model can select a test. A follow-up includes the preceding question. Open the evidence graph to inspect source versions, direct links and inferred objections. Experiments track your measured observations manually.
6. In Reports generate a snapshot. AI investigation uses the latest saved question and its filters. Download CSV or use Print / PDF and choose Save as PDF.

## Bring your own data

Use an empty workspace. Data Sources accepts UTF-8 CSV, TSV, TXT, Markdown, HTML, JSON object or array, XLSX first worksheet, DOCX and text PDFs. Scanned PDFs require prior OCR. Limits are 50 files, 10 MB per upload, 150 columns and 10,000 input records per file.

Use ISO dates and consistent currency. Supported dimensions are date, campaign, channel, product, segment, message, landing_page and attribution. Include at least one measure or feedback or document. Measures are impressions, clicks, sessions, leads, purchases, new_customers, spend and revenue. Use non-negative counts. Undated data is included in every current range. Only dated observations enter time trends and previous periods.

If a column is ambiguous, open Mapping Review and confirm its meaning before publication. Leaving a column unmapped discards it from normalized data. Skip defers the entire review. Inspect a source for preview, stages, errors and version. Retry rebuilds the source and clears approval. Identical normalized records in a single file count once. Overlapping exports from different files can double-count. Remove an obsolete export before importing a replacement.

## Local model and drafts

On Windows, Start Marketing Copilot.cmd starts local AI automatically. Check AI Model Settings for Online. For hosted instances, open AI Model Settings as owner or administrator. Create a pairing code and use it within ten minutes. On the Ollama computer start an installed completion model through the companion.

~~~powershell
.venv/Scripts/python connector.py http://127.0.0.1:8100 llama3.2:1b
~~~

Enter the code at the private prompt. For a remote SaaS use its HTTPS origin. The companion polls outbound and contacts Ollama only on 127.0.0.1:11434. Keep the terminal open. Revoke the connector in Settings to invalidate its token. Pair again after restarting the companion. The service retains the workspace, indexes and prompts. Local inference changes where generation runs.

For Content Studio upload approved product information as a JSON record with product and document fields. Upload brand guidance as separate plain text. Approve both sources, then enter the exact product name and brief. Compare both variants and inspect their citations. Edits produce unverified versions. Review for unsupported claims. There is no send or publish control.

## Administration

Owners and administrators can issue a private invitation code to a registered email. Recipients sign in and redeem the code in Settings within seven days. Analysts can upload and analyze, marketers can draft and record experiments, reviewers can review mappings and evidence, viewers have read access. Workspace membership also gates the API.

For Evaluation Center select relevant records before submitting a query. Precision uses five slots, recall uses the labeled set, MRR uses the first relevant rank and nDCG uses binary relevance. Expected revenue is optional. Missing labels are unscored.

## Imports and retention

Each integration has its own encrypted credential and cursor. Use the required access listed on its card. The first synchronization covers the previous 30 days through yesterday. Subsequent syncs fetch new days. If the worker is enabled you can request daily synchronization. Check both the import status and the Data Sources processing result. Reconnect expired tokens. Disconnect removes the stored credential. Revoke provider access separately.

Retention is zero by default. In the worker profile, a positive number of days permanently removes aged sources and their indexes, plus expired investigations, drafts, evaluations and report snapshots. Existing exports, external copies, experiment records and audit logs have separate lifetimes. Use manual deletion in the local profile.
