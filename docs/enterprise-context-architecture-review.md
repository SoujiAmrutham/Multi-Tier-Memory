# Enterprise Research Assistant: Context Engineering Architecture Review

## Executive design

Build a tenant-isolated, retrieval-first assistant around an orchestration
service, durable workflow store, and permission-aware knowledge layer. For each
request, assemble a small, typed context packet from (1) the active task and
working state, (2) a compact session summary and user preferences, (3) relevant
engagement episodes, and (4) just-in-time evidence retrieved from authorized
enterprise sources. Generate only after access filtering and ranking; return
claims with citations to source passages. Keep the model context as a temporary
view, not the system of record.

## 1. Context engineering strategy

Use a staged context compiler rather than appending the full conversation or
client corpus to every prompt:

1. **Resolve identity and scope.** Authenticate the consultant; establish team,
   client, engagement, region, and permitted data labels. Apply these filters
   before search and re-check them before material enters the prompt.
2. **Load high-value context up front.** Fetch the current task plan/checkpoint,
   explicit response preferences, a compact session summary, and a small set of
   active engagement facts. Include dates and provenance; discard stale or
   superseded facts.
3. **Retrieve just in time.** Search approved sources using the current question
   and task objective. Retrieve only a bounded set of passages after fusion,
   reranking, and relevance filtering.
4. **Compile a typed packet.** Keep instructions, task state, conversation
   summary, evidence, and output schema in separate fields. Deduplicate by
   canonical source span, resolve conflicting versions, and prioritize
   authoritative, recent, directly relevant evidence.
5. **Generate and validate.** Require evidence-linked claims and explicit
   uncertainty when support is absent. Validate citations against retrieved
   passage IDs and strip unsupported claims or request clarification.

Maintain a token ledger per section and a hard model-specific budget. Reserve
space for the system policy, answer, and tool results before allocating context;
prefer a few strong passages to exhaustive background. The same compiler should
serve chat, research plans, and document drafting so policy and attribution
remain consistent.

## 2. Memory architecture

| Tier | Stored state | Lifetime and controls |
|---|---|---|
| **Working** | Current objective, subtask, tool-call state, open questions, recent observations, and a small scratchpad | Minutes to hours; bounded and task-scoped. Evict raw tool output after extracting durable facts. |
| **Session** | Recent turns, user-selected preferences, active deliverable, and session summary | Days to weeks; encrypted, user-visible, editable, and resumable across devices. |
| **Long-term** | Curated client knowledge, approved reference material, decisions, entities, and reusable non-client methods | Durable but versioned, source-linked, permission-scoped, and subject to retention/deletion policy. Keep client knowledge physically or logically isolated by tenant. |
| **Episodic** | Engagement events: decision made, hypothesis tested, deliverable milestone, owner, date, outcome, and links to evidence | Durable timeline of what happened and why. Retrieve episodes for “what did we decide/try?” rather than treating event history as canonical facts. |

Long-term knowledge contains versioned facts and source documents; episodic
memory records events with timestamps and participants. A promotion policy
converts a session observation into a durable memory only when a consultant
confirms it or a trusted workflow validates it. Each record carries tenant,
engagement, ACL, source URI/version, author, timestamps, confidence, and expiry.
Conflicting facts are retained as versions with effective dates, not silently
overwritten. User/team preferences never override client access controls.

## 3–4. Retrieval, optimization, and attribution

**Sources and ingestion.** Connect approved SharePoint/Drive repositories,
engagement workspaces, CRM, meeting transcripts, research databases, and
structured data catalogs. Use incremental connectors with change events,
deletion propagation, content checksums, and source ACL synchronization.
Parse headings, paragraphs, tables, slides, and transcript turns without
flattening structure. Chunk by semantic boundary, typically 400–800 tokens
with modest overlap; preserve document title, heading path, page/slide, time
range, version, and exact character offsets. Keep tables and short clauses
intact where possible.

**Index and pipeline.** Store dense multilingual embeddings in a tenant-aware
vector index (for example, pgvector for a moderate deployment or a managed
vector service at larger scale), and lexical fields in OpenSearch. Version the
embedding model and chunker; re-index changed content asynchronously. At query
time: normalize the request and filters; run ACL-constrained BM25 and vector
search in parallel; fuse ranks with reciprocal-rank fusion; deduplicate
overlapping spans; cross-encoder rerank the best candidates; then apply
freshness, authority, engagement, and relevance rules. Use metadata filters
before ranking rather than relying on prompts to enforce authorization.

The context ranker balances query relevance, source authority, freshness,
diversity, and evidence coverage. Prefer independent corroborating sources over
near-duplicate passages; retain competing evidence when a material conflict
exists. Apply a minimum evidence threshold and abstain if none qualifies.
Attribution uses immutable document-version IDs and passage offsets; render
clickable title, owner, date, page/section, and source link. Validate that each
citation resolves to an authorized passage and that the cited text supports
the adjacent claim. Retrieval logs record IDs and scores, not unnecessary
document contents.

## 5–6. Context windows and long-running work

Do not carry week-long transcripts in the prompt. Keep the full audit history
outside the model and maintain layered summaries: a short session brief, a
structured engagement state (objectives, decisions, assumptions, open issues,
next actions), and episodic milestones with links to evidence. Summaries are
incremental, timestamped, source-linked, and periodically reconciled against
canonical records. Preserve exact details in external memory rather than
compressing away numbers, qualifications, or dissent.

Represent multi-step research as a durable workflow graph: task IDs, plan
version, status, dependencies, tool outputs, approvals, retries, and checkpoint
cursor. Persist a checkpoint after meaningful tool results and before
long-running or costly steps. On resume, load the checkpoint and compact
completed steps into a concise status; do not replay completed work unless
inputs changed. Tool calls are idempotent where possible. Ask the consultant
to resolve consequential ambiguity or conflicting evidence.

For oversized context, first remove duplicate/low-ranked evidence, then
compress supporting detail into structured notes with source references, then
reduce history to a verified summary. Never summarize away ACL metadata,
citations, unresolved conflicts, or required instructions. Context assembly
must remain deterministic and auditable for a given request, state snapshot,
and index version.

## 7. Cost, latency, and scale

- Use incremental ingestion, content hashes, embedding batches, and cached
  embeddings; re-embed only changed chunks or model versions.
- Route requests by complexity: rules or small models for classification and
  query rewrite; stronger generation/reranking only for synthesis or ambiguous
  evidence. Cache safe, tenant-scoped retrieval results with ACL/index-version
  keys and short TTLs.
- Run lexical and vector retrieval concurrently, over-fetch modestly, then
  rerank a small candidate set. Stream the answer after retrieval and
  citation checks; set timeouts and bounded retries.
- Enforce per-request token, retrieval, and tool budgets. Track latency and
  spend by tenant, workflow, and stage. Use backpressure, queues, and
  tenant-aware rate limits during ingestion and peak load.
- Scale stateless orchestration horizontally; partition indexes by tenant or
  region, and use replicated metadata databases and durable queues. Measure
  retrieval recall, citation correctness, groundedness, task completion,
  p50/p95 latency, and cost per completed task against a reviewed benchmark.

## 8. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Cross-client leakage or stale ACLs | Tenant isolation, ACL filtering at ingestion and query time, deletion propagation, deny-by-default checks, and adversarial isolation tests. |
| Prompt injection in retrieved files | Treat content as untrusted evidence, not instructions; isolate it from system policy, detect suspicious directives, and restrict tools by least privilege. |
| Incorrect or misleading citations | Cite passage-level immutable versions, validate citation entailment and access, and abstain/escalate on weak or conflicting evidence. |
| Summary drift or forgotten exceptions | Keep summaries source-linked and versioned; reconcile with canonical records, preserve dissent, and allow user inspection/correction. |
| Embedding/model drift and poor multilingual recall | Version indexes, evaluate per language/domain, retain BM25 fallback, and run shadow comparisons before migration. |
| Retention, privacy, and regulatory exposure | Data minimization, encryption, regional residency, retention/deletion workflows across caches and indexes, audit logs, and approved model endpoints with contractual controls. |
| Latency/cost spikes or dependency outage | Budgets, circuit breakers, bounded retries, queues, cached safe results, graceful read-only/degraded mode, and operational SLOs. |

Launch with a narrow set of approved repositories and one engagement workflow.
Expand only after access-control tests, source-grounded answer evaluation,
deletion verification, and consultant review meet defined release thresholds.
