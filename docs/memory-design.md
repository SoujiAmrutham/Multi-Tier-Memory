# Memory design

## The four tiers

| Tier | Lifetime / contents | Implementation |
|---|---|---|
| Working | One live `MemoryAgent`; active user task, workflow stage, and up to four recent tool outputs (500 characters each) | In-memory dictionary; intentionally not persisted |
| Session | Across turns and process restarts for a session ID; ordered user/assistant messages, response-style preferences, and latest task progress | SQLite `sessions` and `messages` tables |
| Long-term | Across all sessions; explicitly remembered facts and reusable knowledge | SQLite `memories` table with source, chunk, timestamp, hash, and sparse term vector |
| Retrieval context | Per question; selected long-term chunks joined with recent session history/preferences | Ranked just-in-time results plus up-front session context; discarded after the response |

SQLite enables multi-session persistence without external infrastructure. A new
CLI invocation uses the same `memory.db`; `--session` resumes a chosen
conversation, while a new random session ID creates a separate session that can
still retrieve the shared long-term memory.

## Writes and lifecycle

`/remember TEXT` writes directly to long-term memory. The natural-language
`Remember that ...` form does the same and receives a confirmation. Repeated
normalized chunks are deduplicated by SHA-256. A preference phrased as
`I prefer ...` is recorded in session preferences and loaded into subsequent
responses. Each turn appends both user and assistant messages and updates task
progress. Working memory is deliberately ephemeral and bounded.

## Context and privacy

Recent session history is limited to the last eight messages, with each message
trimmed to 500 characters. Retrieved context is relevance-filtered, deduplicated,
limited to five results, and bounded by a configurable character budget.
Long-term facts are shared by all sessions in a database; use separate database
files for separate users or data boundaries. The local fallback sends no data
over the network. An explicitly configured LLM endpoint receives the prompt,
recent history, session preferences, and retrieved memory.

## Limitations

The default vectorizer is transparent, deterministic word-and-bigram TF-IDF,
not a neural embedding model. It captures lexical similarity and term weighting
but can miss paraphrases with no shared terms. For production semantic
generalization, replace the vectorizer/search implementation with a neural
embedding model and vector database while retaining the same source, chunk,
ranking, and attribution contracts. The optional generator is OpenAI-compatible;
the built-in fallback is extractive rather than a local LLM.
