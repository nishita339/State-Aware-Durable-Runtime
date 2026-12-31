"""
Pluggable LLM Provider Adapter for State-Aware Durable Runtime.

Supports OpenAI, Anthropic, Ollama, and local MockLLM models, wrapping model
generations inside the Proposer-Governor-Persistence discipline.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Optional

from state_aware_runtime.config import ActionProposal, SubtaskContract
from state_aware_runtime.mea_loop import AgentInterface

logger = logging.getLogger(__name__)

__all__ = ["OpenAIAdapter", "AnthropicAdapter", "MockLLMAdapter", "create_llm_agent"]


def _estimate_tokens(text: str) -> int:
    """Deterministic ~4-chars-per-token estimator when API usage is absent."""
    return max(1, (len(text) + 3) // 4)


def _extract_json_object(raw: str) -> dict[str, Any]:
    """Parse JSON from raw LLM output, tolerating fenced markdown blocks."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
                return parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                return {}
        return {}


class MockLLMAdapter:
    """
    Offline deterministic agent for testing and reproducible benchmarking
    without requiring external API keys.
    """

    def __init__(self, model_name: str = "mock-gpt-4o") -> None:
        self.model_name = model_name
        self._step_counter = 0
        self.last_tokens_used: int = 0

    def plan_subtasks(
        self, objective: str, current_state: dict[str, Any], history_summary: str
    ) -> list[SubtaskContract]:
        self.last_tokens_used = _estimate_tokens(objective + json.dumps(current_state, default=str) + history_summary) + 120
        return [
            SubtaskContract(
                objective=f"Analyze and initialize: {objective[:50]}",
                preconditions=["workspace_exists = true"],
                postconditions=["file:plan.md"],
                verification_criteria=["file:plan.md"],
                max_actions=5,
            ),
            SubtaskContract(
                objective=f"Execute core implementation for: {objective[:50]}",
                preconditions=["file:plan.md"],
                postconditions=["file:artifact.txt"],
                verification_criteria=["file:artifact.txt"],
                max_actions=8,
            ),
            SubtaskContract(
                objective=f"Validate and benchmark: {objective[:50]}",
                preconditions=["file:artifact.txt"],
                postconditions=["last_exit_code = 0"],
                verification_criteria=["file:artifact.txt"],
                max_actions=5,
            ),
        ]

    def propose_action(
        self, subtask: SubtaskContract, context: dict[str, Any]
    ) -> ActionProposal:
        self._step_counter += 1
        prompt_tokens = _estimate_tokens(subtask.objective + json.dumps(context, default=str))
        self.last_tokens_used = prompt_tokens + 48
        obj = subtask.objective
        if obj.startswith("Analyze"):
            return ActionProposal(
                action_type="tool_call",
                tool_name="write_file",
                parameters={"path": "plan.md", "content": f"# Plan\nObjective: {obj}\n"},
                rationale=f"Write structured plan (step {self._step_counter})",
                estimated_cost=float(self.last_tokens_used),
            )
        if obj.startswith("Execute"):
            return ActionProposal(
                action_type="tool_call",
                tool_name="write_file",
                parameters={"path": "artifact.txt", "content": f"Verified output for: {obj}\n"},
                rationale=f"Generate target artifact (step {self._step_counter})",
                estimated_cost=float(self.last_tokens_used),
            )
        return ActionProposal(
            action_type="tool_call",
            tool_name="list_dir",
            parameters={"path": "."},
            rationale=f"Verify workspace artifacts (step {self._step_counter})",
            estimated_cost=float(self.last_tokens_used),
        )

    def claim_completion(
        self, subtask: SubtaskContract, state: dict[str, Any]
    ) -> dict[str, Any]:
        return {
            "completed": True,
            "evidence": {"step_count": self._step_counter, "state_keys": list(state.keys())},
            "artifacts": ["audit_trail.log"],
            "confidence": 0.95,
        }


class OpenAIAdapter:
    """
    Adapter for OpenAI models (GPT-4o, GPT-4o-mini, o1).
    Translates prompt completions into structured SubtaskContracts and ActionProposals.
    """

    def __init__(self, model: str = "gpt-4o", api_key: Optional[str] = None) -> None:
        self.model = model
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self._client: Any = None
        self.last_tokens_used: int = 0

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                import openai
                self._client = openai.OpenAI(api_key=self.api_key)
            except ImportError:
                raise ImportError("Please install openai: pip install openai")
        return self._client

    def plan_subtasks(
        self, objective: str, current_state: dict[str, Any], history_summary: str
    ) -> list[SubtaskContract]:
        client = self._get_client()
        system_prompt = (
            "You are the Manager agent in a State-Aware Durable Runtime. "
            "Decompose the objective into bounded, sequential subtasks with explicit preconditions, "
            "postconditions, and verification criteria. Output JSON with key 'subtasks'."
        )
        user_prompt = f"Objective: {objective}\nState: {json.dumps(current_state, default=str)}\nCompleted: {history_summary}"

        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
        )
        usage = getattr(response, "usage", None)
        self.last_tokens_used = getattr(usage, "total_tokens", 0) or _estimate_tokens(system_prompt + user_prompt)
        data = _extract_json_object(response.choices[0].message.content or "{}")
        subtasks_raw = data.get("subtasks", [])

        subtasks: list[SubtaskContract] = []
        for s in subtasks_raw:
            subtasks.append(
                SubtaskContract(
                    objective=s.get("objective", "Unnamed subtask"),
                    preconditions=s.get("preconditions", []),
                    postconditions=s.get("postconditions", []),
                    invariants=s.get("invariants", []),
                    forbidden_actions=s.get("forbidden_actions", []),
                    verification_criteria=s.get("verification_criteria", []),
                    max_actions=s.get("max_actions", 10),
                )
            )
        if not subtasks:
            raise ValueError("OpenAIAdapter returned empty subtask plan")
        return subtasks

    def propose_action(
        self, subtask: SubtaskContract, context: dict[str, Any]
    ) -> ActionProposal:
        client = self._get_client()
        system_prompt = (
            "You are the Executor agent proposing a single action for the given subtask. "
            "You operate in a bounded O(1) context. Output JSON with: action_type, tool_name, parameters, rationale."
        )
        user_prompt = (
            f"Subtask: {subtask.objective}\nPostconditions: {subtask.postconditions}\n"
            f"Context: {json.dumps(context, default=str)}"
        )

        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
        )
        usage = getattr(response, "usage", None)
        self.last_tokens_used = getattr(usage, "total_tokens", 0) or _estimate_tokens(system_prompt + user_prompt)
        data = _extract_json_object(response.choices[0].message.content or "{}")
        return ActionProposal(
            action_type=data.get("action_type", "tool_call"),
            tool_name=data.get("tool_name", "bash"),
            parameters=data.get("parameters", {}),
            rationale=data.get("rationale", ""),
            estimated_cost=float(self.last_tokens_used),
            subtask_id=subtask.subtask_id,
        )

    def claim_completion(
        self, subtask: SubtaskContract, state: dict[str, Any]
    ) -> dict[str, Any]:
        client = self._get_client()
        system_prompt = (
            "Determine whether the subtask postconditions are satisfied by the observed state. "
            "Output JSON with: completed (bool), evidence (object), artifacts (list of strings), confidence (float 0..1)."
        )
        user_prompt = (
            f"Subtask: {subtask.objective}\nPostconditions: {subtask.postconditions}\n"
            f"Observed state: {json.dumps(state, default=str)}"
        )
        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
        )
        usage = getattr(response, "usage", None)
        self.last_tokens_used = getattr(usage, "total_tokens", 0) or _estimate_tokens(system_prompt + user_prompt)
        data = _extract_json_object(response.choices[0].message.content or "{}")
        return {
            "completed": bool(data.get("completed", False)),
            "evidence": data.get("evidence", {}),
            "artifacts": data.get("artifacts", []),
            "confidence": float(data.get("confidence", 0.0)),
        }


class AnthropicAdapter:
    """
    Adapter for Anthropic models (Claude 3.5 Sonnet, Claude 3.5 Haiku).
    """

    def __init__(self, model: str = "claude-3-5-sonnet-20241022", api_key: Optional[str] = None) -> None:
        self.model = model
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        self._client: Any = None
        self.last_tokens_used: int = 0

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                import anthropic
                self._client = anthropic.Anthropic(api_key=self.api_key)
            except ImportError:
                raise ImportError("Please install anthropic: pip install anthropic")
        return self._client

    def _message_json(self, system_prompt: str, user_prompt: str, max_tokens: int = 1024) -> dict[str, Any]:
        client = self._get_client()
        response = client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        usage = getattr(response, "usage", None)
        if usage is not None:
            self.last_tokens_used = getattr(usage, "input_tokens", 0) + getattr(usage, "output_tokens", 0)
        else:
            self.last_tokens_used = _estimate_tokens(system_prompt + user_prompt)
        text = "".join(
            getattr(block, "text", "")
            for block in getattr(response, "content", [])
            if getattr(block, "type", "text") == "text"
        )
        return _extract_json_object(text)

    def plan_subtasks(
        self, objective: str, current_state: dict[str, Any], history_summary: str
    ) -> list[SubtaskContract]:
        system_prompt = (
            "You are the Manager agent in a State-Aware Durable Runtime. "
            "Respond ONLY with a JSON object containing 'subtasks': a list of objects with "
            "objective, preconditions, postconditions, verification_criteria, max_actions."
        )
        user_prompt = f"Objective: {objective}\nState: {json.dumps(current_state, default=str)}\nCompleted: {history_summary}"
        data = self._message_json(system_prompt, user_prompt, max_tokens=2048)
        subtasks = [
            SubtaskContract(
                objective=s.get("objective", "Unnamed subtask"),
                preconditions=s.get("preconditions", []),
                postconditions=s.get("postconditions", []),
                invariants=s.get("invariants", []),
                forbidden_actions=s.get("forbidden_actions", []),
                verification_criteria=s.get("verification_criteria", []),
                max_actions=s.get("max_actions", 10),
            )
            for s in data.get("subtasks", [])
        ]
        if not subtasks:
            raise ValueError("AnthropicAdapter returned empty subtask plan")
        return subtasks

    def propose_action(
        self, subtask: SubtaskContract, context: dict[str, Any]
    ) -> ActionProposal:
        system_prompt = (
            "You are the Executor agent operating in a bounded O(1) context. "
            "Respond ONLY with JSON containing: action_type, tool_name, parameters, rationale."
        )
        user_prompt = (
            f"Subtask: {subtask.objective}\nPostconditions: {subtask.postconditions}\n"
            f"Context: {json.dumps(context, default=str)}"
        )
        data = self._message_json(system_prompt, user_prompt, max_tokens=1024)
        return ActionProposal(
            action_type=data.get("action_type", "tool_call"),
            tool_name=data.get("tool_name", "bash"),
            parameters=data.get("parameters", {}),
            rationale=data.get("rationale", ""),
            estimated_cost=float(self.last_tokens_used),
            subtask_id=subtask.subtask_id,
        )

    def claim_completion(
        self, subtask: SubtaskContract, state: dict[str, Any]
    ) -> dict[str, Any]:
        system_prompt = (
            "Determine whether the subtask postconditions are satisfied by observed state. "
            "Respond ONLY with JSON containing: completed (bool), evidence (object), artifacts (list), confidence (float)."
        )
        user_prompt = (
            f"Subtask: {subtask.objective}\nPostconditions: {subtask.postconditions}\n"
            f"Observed state: {json.dumps(state, default=str)}"
        )
        data = self._message_json(system_prompt, user_prompt, max_tokens=512)
        return {
            "completed": bool(data.get("completed", False)),
            "evidence": data.get("evidence", {}),
            "artifacts": data.get("artifacts", []),
            "confidence": float(data.get("confidence", 0.0)),
        }


def create_llm_agent(provider: str = "mock", model: Optional[str] = None) -> AgentInterface:
    """Factory function to instantiate the appropriate LLM adapter."""
    provider_lower = provider.lower()
    if provider_lower == "openai":
        return OpenAIAdapter(model=model or "gpt-4o")
    elif provider_lower == "anthropic":
        return AnthropicAdapter(model=model or "claude-3-5-sonnet-20241022")
    return MockLLMAdapter(model_name=model or "mock-agent")
