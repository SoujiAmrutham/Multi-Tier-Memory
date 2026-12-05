import json
import tempfile
from pathlib import Path

from .agent import MemoryAgent
from .database import MemoryStore


CASES = [
    {
        "text": "The project is a multi-tier memory agent using SQLite and local TF-IDF retrieval.",
        "source": "project-brief",
        "query": "Which database and retrieval method does the project use?",
        "expected": "project-brief",
    },
    {
        "text": "Amara prefers concise answers and wants source citations included.",
        "source": "user-profile",
        "query": "What response style and citations does Amara prefer?",
        "expected": "user-profile",
    },
    {
        "text": "The demo's session identifier is demo-session-1 and it stores conversation history.",
        "source": "demo-session",
        "query": "Which session ID contains the conversation history demo?",
        "expected": "demo-session",
    },
    {
        "text": "The retrieval pipeline splits documents into overlapping chunks and ranks cosine similarity.",
        "source": "retrieval-notes",
        "query": "How are documents divided and ranked during retrieval?",
        "expected": "retrieval-notes",
    },
]


def run_evaluation() -> dict[str, float | int]:
    with tempfile.TemporaryDirectory() as temp_dir:
        store = MemoryStore(Path(temp_dir) / "evaluation.db")
        for case in CASES:
            store.add_memory(case["text"], case["source"])
        hit_count = 0
        reciprocal_ranks = []
        relevance = []
        for case in CASES:
            results = store.search(case["query"], limit=3)
            rank = next(
                (index for index, item in enumerate(results, start=1)
                 if item["source"] == case["expected"]),
                None,
            )
            hit_count += rank is not None
            reciprocal_ranks.append(1 / rank if rank else 0)
            relevance.append(
                sum(item["source"] == case["expected"] for item in results)
                / len(results)
                if results else 0
            )

        agent = MemoryAgent(store, "consistency-a")
        agent.remember(
            "Amara's preferred programming language is Python.", "consistency-test"
        )
        first = agent.ask("What programming language does Amara prefer?")["answer"]
        second = agent.ask("What programming language does Amara prefer?")["answer"]
        consistency = float(first == second)
        store.close()
    return {
        "queries": len(CASES),
        "retrieval_accuracy_at_3": hit_count / len(CASES),
        "mean_reciprocal_rank_at_3": sum(reciprocal_ranks) / len(reciprocal_ranks),
        "mean_context_relevance_at_3": sum(relevance) / len(relevance),
        "response_consistency": consistency,
    }


if __name__ == "__main__":
    print(json.dumps(run_evaluation(), indent=2, sort_keys=True))
