"""
agents/base_agent.py — Base class for all pipeline agents.

BASELINE LIMITATION (Inconsistent context):
All agents communicate via plain text strings. There is no structured
shared state object — each agent receives a raw string from the previous
agent and returns a raw string. This is a deliberate design choice to
faithfully reproduce the MetaGPT baseline's communication model.
"""

from __future__ import annotations
import time
import anthropic
from config import config


class BaseAgent:
    """
    Base class for MetaGPT-style pipeline agents.

    Each agent:
      - Receives a plain-text context string from the previous agent
      - Calls the LLM with a role-specific system prompt
      - Returns a plain-text response string to the next agent

    No structured state is maintained between agents (baseline limitation).
    """

    name: str = "BaseAgent"
    role_description: str = "A generic AI agent."

    def __init__(self, verbose: bool = False, dry_run: bool = False):
        self.verbose = verbose
        self.dry_run = dry_run
        self._client = None
        self._messages: list[dict] = []   # plain-text conversation history
        self._call_count = 0
        self._total_tokens = 0

    @property
    def client(self) -> anthropic.Anthropic:
        if self._client is None:
            self._client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        return self._client

    def _build_system_prompt(self) -> str:
        """Override in subclasses to provide role-specific instructions."""
        return self.role_description

    def _call_llm(self, user_message: str) -> str:
        """
        Send a message to the LLM and return the text response.

        BASELINE NOTE: Each agent call is independent — no shared memory,
        no structured state handoff, just plain text in and plain text out.
        """
        if self.dry_run:
            return self._mock_response(user_message)

        self._messages.append({"role": "user", "content": user_message})

        start = time.time()
        response = self.client.messages.create(
            model=config.MODEL,
            max_tokens=4096,
            system=self._build_system_prompt(),
            messages=self._messages,
        )
        elapsed = time.time() - start

        assistant_text = response.content[0].text
        self._messages.append({"role": "assistant", "content": assistant_text})

        self._call_count += 1
        self._total_tokens += response.usage.input_tokens + response.usage.output_tokens

        if self.verbose:
            print(f"  [{self.name}] LLM call #{self._call_count} "
                  f"({elapsed:.1f}s, {response.usage.input_tokens}+{response.usage.output_tokens} tokens)")

        return assistant_text

    def _mock_response(self, user_message: str) -> str:
        """Return a deterministic mock response for dry-run mode."""
        return f"[DRY-RUN] {self.name} processed: {user_message[:100]}..."

    def run(self, context: str) -> str:
        """
        Execute the agent's task.
        Subclasses must override this method.

        Args:
            context: Plain text input from the previous pipeline stage.

        Returns:
            Plain text output for the next pipeline stage.
        """
        raise NotImplementedError

    def reset(self) -> None:
        """Clear conversation history (used between pipeline runs)."""
        self._messages = []
        self._call_count = 0
        self._total_tokens = 0

    @property
    def stats(self) -> dict:
        return {
            "agent": self.name,
            "llm_calls": self._call_count,
            "total_tokens": self._total_tokens,
        }
