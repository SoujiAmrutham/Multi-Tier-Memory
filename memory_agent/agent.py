import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

from .database import MemoryStore
from .retrieval import optimize_context


_PREFERENCE_RE = re.compile(
    r"\bI prefer(?:\s+that)?\s+(.+?)(?:[.!?]|$)", re.IGNORECASE
)
_REMEMBER_RE = re.compile(
    r"^\s*(?:remember(?:\s+that)?|save(?:\s+this)?(?:\s+to\s+memory)?[: ]+)\s*(.+?)\s*$",
    re.IGNORECASE,
)


class MemoryAgent:
    """Agent combining ephemeral working state, session history, and long-term RAG."""

    def __init__(
        self,
        store: MemoryStore,
        session_id: str,
        top_k: int = 5,
        max_context_chars: int = 3500,
    ) -> None:
        if not session_id.strip():
            raise ValueError("session_id must not be empty")
        self.store = store
        self.session_id = session_id
        self.top_k = top_k
        self.max_context_chars = max_context_chars
        self.working_memory: dict[str, Any] = {
            "current_task": None,
            "recent_tool_outputs": [],
            "workflow_state": {},
        }
        self.store.create_session(session_id)

    def remember(self, text: str, source: str | None = None) -> int:
        if not text.strip():
            raise ValueError("memory text must not be empty")
        return self.store.add_memory(
            text.strip(), source or "session:" + self.session_id
        )

    def add_tool_output(self, name: str, output: str, max_items: int = 4) -> None:
        outputs = self.working_memory["recent_tool_outputs"]
        outputs.append({"name": name, "output": output[:500]})
        self.working_memory["recent_tool_outputs"] = outputs[-max_items:]

    def _remember_intent(self, user_text: str) -> str | None:
        match = _REMEMBER_RE.match(user_text)
        if not match:
            return None
        text = match.group(1).strip()
        if not text:
            return None
        added = self.remember(text)
        return (
            f"Saved this to long-term memory ({added} new chunk"
            f"{'' if added == 1 else 's'})."
        )

    def _upfront_context(self) -> tuple[list[dict[str, str]], dict[str, Any]]:
        history = self.store.recent_messages(self.session_id, limit=8)
        history = [
            {"role": message["role"], "content": message["content"][-500:]}
            for message in history
        ]
        session_data = self.store.get_session_data(self.session_id)
        return history, session_data

    def _fallback_answer(
        self,
        memories: list[dict[str, Any]],
        session_data: dict[str, Any],
        history: list[dict[str, str]],
    ) -> str:
        if memories:
            best = memories[0]
            answer = best["text"].strip()
            return answer + f"\n\nSource: [M{best['id']}] {best['source']}"
        previous_answer = next(
            (message["content"] for message in reversed(history)
             if message["role"] == "assistant"),
            None,
        )
        if previous_answer:
            return "From our recent conversation: " + previous_answer
        preferences = session_data.get("preferences", {})
        if preferences:
            preference_text = "; ".join(
                f"{key}: {value}" for key, value in sorted(preferences.items())
            )
            return (
                "I don't have a relevant long-term memory for that yet. "
                f"Your saved session preferences are: {preference_text}."
            )
        return (
            "I don't have a relevant memory for that yet. "
            "Tell me what to remember, and I can use it in a later session."
        )

    @staticmethod
    def _generate_with_openai(
        user_text: str,
        history: list[dict[str, str]],
        session_data: dict[str, Any],
        memories: list[dict[str, Any]],
    ) -> str:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is required for configured LLM generation")
        endpoint = os.environ.get(
            "OPENAI_BASE_URL", "https://api.openai.com/v1"
        ).rstrip("/") + "/chat/completions"
        model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        citations = "\n".join(
            f"[M{item['id']}] ({item['source']}): {item['text']}" for item in memories
        ) or "(No relevant long-term memories retrieved.)"
        prompt = (
            "Answer using the supplied context. Do not invent remembered facts. "
            "Cite memory IDs such as [M12] when using retrieved memories. "
            "If context is insufficient, say so. Session preferences: "
            + json.dumps(session_data.get("preferences", {}), ensure_ascii=False)
            + "\nTask state: "
            + json.dumps(session_data.get("task_state", {}), ensure_ascii=False)
            + "\nRetrieved memories:\n"
            + citations
        )
        messages = [{"role": "system", "content": prompt}]
        messages.extend(history)
        messages.append({"role": "user", "content": user_text})
        payload = json.dumps(
            {"model": model, "messages": messages, "temperature": 0}
        ).encode("utf-8")
        request = urllib.request.Request(
            endpoint,
            data=payload,
            headers={
                "Authorization": "Bearer " + api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"LLM generation failed: {exc}") from exc
        try:
            answer = result["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise RuntimeError("LLM response did not contain a chat completion") from exc
        source_lines = [
            f"[M{item['id']}] {item['source']}" for item in memories
        ]
        if source_lines and not re.search(r"\[M\d+\]", answer):
            answer += "\n\nSources: " + "; ".join(source_lines)
        return answer

    def ask(self, user_text: str) -> dict[str, Any]:
        question = user_text.strip()
        if not question:
            raise ValueError("question must not be empty")
        self.working_memory["current_task"] = question
        self.working_memory["workflow_state"] = {
            "stage": "retrieving",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

        history, session_data = self._upfront_context()
        preference_match = _PREFERENCE_RE.search(question)
        if preference_match:
            preference = preference_match.group(1).strip()
            self.store.update_session_data(
                self.session_id, preferences={"response_style": preference}
            )
            session_data = self.store.get_session_data(self.session_id)

        explicit_memory_response = self._remember_intent(question)
        retrieved = self.store.search(question, limit=max(self.top_k * 2, self.top_k))
        context = optimize_context(
            retrieved, max_chars=self.max_context_chars, min_score=0.04
        )[: self.top_k]
        if explicit_memory_response:
            answer = explicit_memory_response
        elif os.environ.get("OPENAI_API_KEY"):
            answer = self._generate_with_openai(
                question, history, session_data, context
            )
        else:
            answer = self._fallback_answer(context, session_data, history)

        self.store.save_message(self.session_id, "user", question)
        self.store.save_message(self.session_id, "assistant", answer)
        self.store.update_session_data(
            self.session_id,
            task_state={
                "last_task": question[:300],
                "last_stage": "answered",
                "last_updated": datetime.now(timezone.utc).isoformat(),
            },
        )
        self.working_memory["workflow_state"]["stage"] = "answered"
        self.working_memory["recent_tool_outputs"] = (
            self.working_memory["recent_tool_outputs"][-4:]
        )
        return {"answer": answer, "sources": context, "working_memory": self.working_memory}
