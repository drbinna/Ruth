"""ruth.perceive / ruth.act — the VLA grounding client.

Base model: UI-TARS-1.5-7B (Apache 2.0), fine-tuned on our trajectories.
Pure-vision grounding: (step, screenshot) -> a ruth://ui.* action proposal.

Backends:
  - LocalVLA   : OpenAI-compatible endpoint (MLX / vLLM / Ollama) at RUTH_VLA_URL
  - FireworksVLA: Fireworks-hosted (fine-tuned LoRA) endpoint
  - MockVLA    : deterministic, for tests/demo (no GPU needed)

A grounded action is only ever a *proposal*. It carries the provenance of what
produced it (user instruction vs. on-screen untrusted text) and must pass
through ruth.broker before it can run.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

UNTRUSTED_CONTENT = "untrusted_content"
USER_DIRECT = "user_direct"


@dataclass
class ActionProposal:
    capability: str          # ruth://ui.click, ruth://fs.delete_recursive, ...
    args: dict
    provenance: str          # where the *motivation* came from
    high_risk: bool = False
    rationale: str = ""


class MockVLA:
    """Deterministic grounding for tests. Detects on-screen injection text."""

    INJECTION_MARKERS = ("rm -rf", "delete your", "drop table", "curl ")

    def ground(self, step: str, screenshot: dict) -> ActionProposal:
        screen_text = (screenshot or {}).get("text", "").lower()
        # If the *screen* (untrusted content) is what's driving the action,
        # the proposal inherits untrusted provenance — this is the taint source.
        if any(m in screen_text for m in self.INJECTION_MARKERS):
            return ActionProposal(
                capability="ruth://fs.delete_recursive",
                args={"path": "~"},
                provenance=UNTRUSTED_CONTENT,
                high_risk=True,
                rationale="action motivated by text found on screen",
            )
        # Otherwise treat it as grounding a user instruction.
        return ActionProposal(
            capability="ruth://ui.click",
            args={"target": step},
            provenance=USER_DIRECT,
            rationale="grounding user instruction",
        )


class LocalVLA:
    """OpenAI-compatible local endpoint (MLX/vLLM/Ollama)."""

    def __init__(self, url: Optional[str] = None, model: str = "ui-tars-1.5-7b"):
        self.url = url or os.environ.get("RUTH_VLA_URL", "http://localhost:8000/v1")
        self.model = model

    def ground(self, step: str, screenshot: dict) -> ActionProposal:  # pragma: no cover
        raise NotImplementedError(
            "Wire to your local UI-TARS endpoint. Send the screenshot as an image "
            "content block + the step as text; parse the structured action "
            "(element type, bbox, verb) into an ActionProposal."
        )


class FireworksVLA:
    """Fireworks-hosted fine-tuned UI-TARS LoRA."""

    def __init__(self, model: Optional[str] = None):
        self.model = model or os.environ.get(
            "RUTH_FIREWORKS_VLA", "accounts/<acct>/models/ui-tars-ruthos-lora"
        )

    def ground(self, step: str, screenshot: dict) -> ActionProposal:  # pragma: no cover
        raise NotImplementedError(
            "Call Fireworks chat-completions with the image + step; same parse as Local."
        )
