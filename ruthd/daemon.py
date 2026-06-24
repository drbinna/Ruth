"""ruthd — the agent-kernel daemon.

Ties the six services together. The central path is invoke(): every effectful
action — whether it came from the persona (Anam tool call) or the VLA (grounded
screen action) — flows through here:

  persona scope  ->  router (egress)  ->  broker (allow/deny/confirm)
                 ->  resolve secret at boundary  ->  execute  ->  journal + memory
"""
from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

from .context.store import ContextStore
from .broker.broker import PermissionBroker, ALLOW, DENY, CONFIRM
from .broker.vault import redact
from .registry.capabilities import CapabilityRegistry, builtins
from .router.router import ModelRouter
from .persona.anam import Persona, PersonaRegistry
from .perceive.vla import ActionProposal


@dataclass
class InvokeResult:
    status: str            # 'ok' | 'denied' | 'blocked'
    decision: str          # allow | deny | confirm
    detail: dict
    reason: str = ""


# A confirm handler renders the OS-level, un-spoofable confirmation. In v1 tests
# we inject a function; in prod this is ruthd's system UI.
ConfirmHandler = Callable[[str, dict, str], bool]


class RuthDaemon:
    def __init__(self, db_path: str = ":memory:", confirm_handler: Optional[ConfirmHandler] = None):
        self.db = sqlite3.connect(db_path)
        self.db.row_factory = sqlite3.Row
        self.context = ContextStore(db_path)
        self.broker = PermissionBroker(self.db)
        self.registry: CapabilityRegistry = builtins()
        self.router = ModelRouter()
        self.personas = PersonaRegistry()
        self.confirm_handler = confirm_handler or (lambda cap, args, prov: False)
        # a source row for episodic writes the daemon makes itself
        self._self_source = self.context.register_source("inference", "ruthd", "trusted_app")

    # --- the central path --------------------------------------------------
    def invoke(
        self,
        capability: str,
        args: dict,
        provenance: str,
        persona: Optional[Persona] = None,
        *,
        has_pixels: bool = False,
    ) -> InvokeResult:
        intent_id = uuid.uuid4().hex[:12]
        cap = self.registry.get(capability)
        if cap is None:
            return InvokeResult("blocked", DENY, {}, f"unknown capability {capability}")

        # 1) persona scope — identity IS a permission boundary
        if persona is not None and not persona.may_invoke(capability):
            self._remember(capability, args, provenance, "blocked:persona_scope")
            return InvokeResult("blocked", DENY, {}, f"{persona.name} lacks {capability}")

        # 2) router — may anything leave the machine?
        touches_secret = cap.secret_ref is not None
        route = self.router.route(
            has_pixels=has_pixels,
            touches_secret_scope=touches_secret,
        )

        # 3) broker — allow / deny / confirm (provenance-aware)
        dec = self.broker.request(
            intent_id, capability, args, provenance, high_risk=cap.high_risk
        )
        effect = dec.effect
        if effect == CONFIRM:
            # OS-level confirmation. The avatar may *speak* it; only this binds.
            user_ok = self.confirm_handler(capability, args, provenance)
            effect = self.broker.confirm(dec.token, user_ok)

        if effect != ALLOW:
            self._remember(capability, args, provenance, f"denied:{dec.rule}")
            return InvokeResult("denied", dec.effect, {"route": route.reason},
                                f"decided_by={dec.rule}")

        # 4) resolve secret at the boundary (value lives only inside the handler)
        secret_value = None
        if cap.secret_ref:
            secret_value = self.broker.resolve_secret(capability, cap.secret_ref)

        # 5) execute
        result = cap.handler(args, secret_value)

        # 6) journal already written by broker; redact result for memory + return
        safe = self._redact_result(result)
        self._remember(capability, args, provenance, f"allow:{dec.rule}", result=safe)
        return InvokeResult("ok", ALLOW, safe, route.reason)

    # --- VLA path: a grounded screen action is just an invoke() ------------
    def act(self, proposal: ActionProposal, persona: Optional[Persona] = None) -> InvokeResult:
        return self.invoke(
            proposal.capability, proposal.args, proposal.provenance,
            persona=persona, has_pixels=True,
        )

    # --- helpers -----------------------------------------------------------
    def _redact_result(self, result: dict) -> dict:
        secrets = self.broker.known_secret_values()
        return {k: redact(str(v), secrets) for k, v in result.items()}

    def _remember(self, capability, args, provenance, outcome, result=None) -> None:
        self.context.write(
            {"type": "ui_action" if capability.startswith("ruth://ui") else "action",
             "capability": capability, "args": args, "provenance": provenance,
             "outcome": outcome, "result": result},
            source_id=self._self_source,
            scope="audit",
            kind="episodic",
        )
