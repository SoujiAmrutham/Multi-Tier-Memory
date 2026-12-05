# Multi-Tier Memory & Retrieval Agent

A runnable Python reference agent demonstrating working, session, and persistent
long-term memory alongside retrieval-augmented generation (RAG). It runs locally
with Python's standard library and SQLite; no API key or model download is needed
for the deterministic extractive fallback.

## Quick start

```powershell
python -m memory_agent.cli
```

In the prompt, use `/remember The release date is 18 June.` to persist a fact,
then quit. Start a new session with `python -m memory_agent.cli` and ask
`When is the release date?` The default `memory.db` is shared across sessions.
Use `/session <id>` or `python -m memory_agent.cli --session <id>` to resume a
specific conversation. `/quit` exits. Use `--db path\to\memory.db` to select a
different database.

To run with an OpenAI-compatible chat-completions API, set `OPENAI_API_KEY`,
optionally `OPENAI_BASE_URL` (defaults to `https://api.openai.com/v1`) and
`OPENAI_MODEL` (defaults to `gpt-4o-mini`). Without a key, answers are grounded
extractive responses with visible source citations. Configured API failures are
reported rather than silently replaced by the fallback.

## Architecture

```mermaid
flowchart LR
    U[User / CLI] --> A[Agent orchestrator]
    A --> W[Working memory<br/>active task, workflow, recent tool outputs]
    A --> S[Session memory<br/>SQLite: messages, preferences, task state]
    A --> H[Up-front context loader<br/>recent history + session state]
    A --> R[Just-in-time retrieval]
    R --> C[Chunking + token/bigram TF-IDF vectors]
    C --> V[(Persistent SQLite memory/vector index)]
    V --> Q[Cosine similarity ranking]
    Q --> O[Filter, deduplicate, compact, top-k]
    H --> G[Context assembly]
    O --> G
    G --> L{Generation}
    L -->|OPENAI_API_KEY set| M[OpenAI-compatible chat API]
    L -->|No key| E[Deterministic extractive fallback]
    M --> T[Answer + source IDs]
    E --> T
    T --> U
    A -->|explicit remember| V
```

See [memory design](docs/memory-design.md), [retrieval pipeline](docs/retrieval-pipeline.md),
[evaluation and metrics](docs/evaluation.md), and the [sample multi-session transcript](examples/sample-session.md).
The [enterprise context engineering architecture review](docs/enterprise-context-architecture-review.md)
is a separate production-design assessment for a multi-team consulting research assistant.

## Validate

```powershell
python -m unittest discover -s tests -v
python -m memory_agent.evaluate
```

The evaluation creates and removes a temporary database; it does not modify the
agent's persistent memory file.
