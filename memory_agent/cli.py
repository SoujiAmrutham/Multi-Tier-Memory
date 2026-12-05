import argparse
import uuid

from .agent import MemoryAgent
from .database import MemoryStore


def main() -> None:
    parser = argparse.ArgumentParser(
        description="A persistent multi-tier memory and retrieval agent"
    )
    parser.add_argument("--db", default="memory.db", help="SQLite database path")
    parser.add_argument(
        "--session",
        default=None,
        help="session ID to resume (omit to create a new session)",
    )
    args = parser.parse_args()

    session_id = args.session or str(uuid.uuid4())
    store = MemoryStore(args.db)
    agent = MemoryAgent(store, session_id)
    print(f"Session: {session_id}")
    print("Commands: /remember TEXT, /session ID, /quit")
    try:
        while True:
            try:
                text = input("you> ").strip()
            except EOFError:
                break
            if not text:
                continue
            if text == "/quit":
                break
            if text.startswith("/session "):
                session_id = text[len("/session "):].strip()
                if not session_id:
                    print("Session ID cannot be empty.")
                    continue
                agent = MemoryAgent(store, session_id)
                print(f"Switched to session: {session_id}")
                continue
            if text.startswith("/remember "):
                added = agent.remember(text[len("/remember "):])
                print(f"agent> Saved {added} new memory chunk(s).")
                continue
            try:
                result = agent.ask(text)
                print("agent> " + result["answer"])
            except (RuntimeError, ValueError) as exc:
                print(f"error> {exc}")
    finally:
        store.close()


if __name__ == "__main__":
    main()
