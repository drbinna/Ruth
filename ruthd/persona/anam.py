"""ruth.persona — the interface layer (Anam).

Anam is the embodiment (CARA-3 face, voice, turn-taking); the brain stays in
ruthd. A RuthOS persona binds the Anam config AND a capability scope — a
persona is an identity *and* a permission boundary.
"""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Persona:
    name: str
    avatar_id: str            # Anam one-shot custom avatar (single photo)
    voice_id: str             # Anam voice clone (15s sample)
    system_prompt: str
    brain: str                # llmId: frontier model (thin) or ruthd endpoint (target)
    allowed_capabilities: list[str] = field(default_factory=list)  # ruth:// globs
    allowed_scopes: list[str] = field(default_factory=lambda: ["public"])

    def may_invoke(self, capability: str) -> bool:
        return any(fnmatch.fnmatch(capability, c) for c in self.allowed_capabilities)

    def may_read(self, scope: str) -> bool:
        return any(fnmatch.fnmatch(scope, s) for s in self.allowed_scopes)


class PersonaRegistry:
    def __init__(self):
        self._p: dict[str, Persona] = {}

    def add(self, persona: Persona) -> None:
        self._p[persona.name] = persona

    def get(self, name: str) -> Optional[Persona]:
        return self._p.get(name)


class AnamClient:
    """Thin wrapper around Anam's session + tool-calling API.

    v1 wiring: Anam connects to a frontier LLM; the whole RuthOS surface is
    exposed as ONE webhook tool, `ruth_invoke(capability, args)`, that hits
    ruthd. Target wiring: point Anam's llmId at a ruthd endpoint.

    Stubbed here (no network/keys). create_session() returns the persona config
    Anam expects; handle_tool_call() is what Anam's webhook posts back to.
    """

    RUTH_INVOKE_TOOL = {
        "type": "webhook",
        "name": "ruth_invoke",
        "description": "Invoke a RuthOS capability on the user's machine.",
        "parameters": {
            "type": "object",
            "properties": {
                "capability": {"type": "string"},
                "args": {"type": "object"},
            },
            "required": ["capability"],
        },
    }

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    def session_config(self, persona: Persona) -> dict:
        return {
            "personaConfig": {
                "name": persona.name,
                "avatarId": persona.avatar_id,
                "voiceId": persona.voice_id,
                "llmId": persona.brain,
                "systemPrompt": persona.system_prompt,
                "tools": [self.RUTH_INVOKE_TOOL],
            }
        }
