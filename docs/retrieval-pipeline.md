# Retrieval pipeline

1. **Write and chunk:** memory text is whitespace-normalized and split into
   overlapping chunks (700 characters, 100-character overlap by default).
   Each chunk retains its source label and timestamp. Normalized duplicate
   chunks are rejected.
2. **Vectorize:** useful word tokens and adjacent word bigrams are counted and
   persisted as sparse term-frequency vectors in SQLite. At query time the
   index computes corpus inverse document frequencies and applies TF-IDF
   weighting to both query and document vectors.
3. **Retrieve:** query/document vector cosine similarity ranks all long-term
   chunks. Search returns IDs, source labels, text, timestamp, and score. This
   is a lightweight lexical embedding index; it needs no model download.
4. **Filter and optimize:** weak matches below 0.04 are excluded; duplicate
   context is removed; only the top five results that fit the 3,500-character
   context budget are kept. Session history is independently capped at eight
   turns and 500 characters per message.
5. **Hybrid assembly:** recent conversation, persisted preferences, and task
   state are loaded up front for each request. Long-term chunks are fetched
   just in time using the current question. Both streams are passed to the
   configured generator. Explicit `remember` requests write to long-term
   memory immediately.
6. **Attribute sources:** each retained chunk carries a stable memory ID and
   source label. The extractive fallback prints the selected memory ID and
   source; the LLM prompt requests IDs and the agent supplies source labels
   when the generated response has no citation.

## Ranking and provenance

The similarity is cosine over TF-IDF sparse vectors:

`tf(t,d) = 1 + ln(count(t,d))`

`idf(t) = 1 + ln((1 + N) / (1 + df(t)))`

Scores are sorted descending, with memory ID as a deterministic tie breaker.
Every result exposes its score and provenance to callers; the CLI response
shows citations so the user can inspect which remembered fact informed an
answer. The ranker currently does not add recency or source-type boosts.

## Generation modes

Without credentials, a deterministic extractive response returns the top
relevant chunk and citation, or explicitly says it has no relevant memory. If
`OPENAI_API_KEY` is set, the agent sends session context and retrieved facts to
an OpenAI-compatible Chat Completions endpoint. Network/configuration failures
are surfaced as errors; they do not silently produce a success-shaped fallback.
