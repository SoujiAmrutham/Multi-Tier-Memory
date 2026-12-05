# Memory evaluation

Run `python -m memory_agent.evaluate` to evaluate a fixed four-query fixture.
The evaluation uses a temporary SQLite database and reports retrieval accuracy
at 3, mean reciprocal rank at 3, mean context relevance at 3, and deterministic
response consistency over two identical questions.

## Latest run

Measured locally with the built-in four-query fixture:

| Metric | Definition |
|---|---|
| Retrieval accuracy@3 | 1.00 (4/4 expected sources in the top three) |
| MRR@3 | 1.00 |
| Context relevance@3 | 0.75 mean precision among returned top-three chunks |
| Response consistency | 1.00 (identical answers on 2 repeated questions) |

These are a local run's results, not a guarantee for other corpora. Re-run the
command after code or fixture changes to refresh the figures.

These are small-fixture functional metrics, not a statistically representative
benchmark. Expand `CASES` in `memory_agent/evaluate.py` with paraphrased queries,
unrelated distractors, multiple relevant sources, and adversarially similar
memories before using the scores to compare production embedding systems.

## Quality checks

The unit suite verifies cross-session persistence and citations, session
preference/history persistence, duplicate rejection, source-aware retrieval,
and context filtering/budgeting. Run:

```powershell
python -m unittest discover -s tests -v
python -m memory_agent.evaluate
```
