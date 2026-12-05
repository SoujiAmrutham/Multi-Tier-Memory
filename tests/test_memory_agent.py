import tempfile
import unittest
from pathlib import Path

from memory_agent.agent import MemoryAgent
from memory_agent.database import MemoryStore
from memory_agent.retrieval import optimize_context


class MemoryAgentTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.temp_dir.name) / "memory.db")

    def tearDown(self):
        self.store.close()
        self.temp_dir.cleanup()

    def test_long_term_memory_survives_new_agent_session(self):
        first = MemoryAgent(self.store, "session-one")
        first.ask("Remember that the launch date is 18 June.")
        second = MemoryAgent(self.store, "session-two")
        result = second.ask("When is the launch date?")
        self.assertIn("18 June", result["answer"])
        self.assertEqual(result["sources"][0]["source"], "session:session-one")
        self.assertTrue(result["answer"].find("[M") >= 0)

    def test_session_preferences_and_history_persist(self):
        first = MemoryAgent(self.store, "session-one")
        first.ask("I prefer concise answers.")
        data = self.store.get_session_data("session-one")
        self.assertEqual(data["preferences"]["response_style"], "concise answers")
        follow_up = first.ask("What response style did I ask for?")
        self.assertIn("concise answers", follow_up["answer"])
        self.assertEqual(len(self.store.recent_messages("session-one")), 4)

    def test_duplicate_memories_are_not_reinserted(self):
        text = "The release is scheduled for Friday."
        self.assertEqual(self.store.add_memory(text, "notes"), 1)
        self.assertEqual(self.store.add_memory(text, "other-source"), 0)

    def test_retrieval_uses_relevance_and_returns_attribution(self):
        self.store.add_memory("The app uses SQLite and TF-IDF vectors.", "architecture")
        self.store.add_memory("The garden needs watering every morning.", "chores")
        results = self.store.search("What vector retrieval does the app use?")
        self.assertEqual(results[0]["source"], "architecture")
        self.assertGreater(results[0]["score"], 0)

    def test_context_optimizer_filters_duplicates_and_caps_size(self):
        hits = [
            {"id": 1, "source": "a", "text": "unique useful context " * 10, "score": 0.9},
            {"id": 2, "source": "b", "text": "unique useful context " * 10, "score": 0.8},
            {"id": 3, "source": "c", "text": "weak context", "score": 0.01},
        ]
        result = optimize_context(hits, max_chars=90, min_score=0.04)
        self.assertEqual(len(result), 1)
        self.assertLessEqual(len(result[0]["text"]), 90)


if __name__ == "__main__":
    unittest.main()
