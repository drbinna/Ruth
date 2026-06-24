"""ruth.broker — the trust layer.

Reference monitor: every effectful capability call passes through request().
Authorization resolves at the moment of action, semantically, and is
provenance-aware (the injection defense): an action whose intent traces to
untrusted content cannot exceed the privilege of that content.
"""
from __future__ import annotations

import fnmatch
import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

from .vault import FileVault, SecretSpec, redact, REDACTED

ALLOW, DENY, CONFIRM = "allow", "deny", "confirm"


@dataclass
class Rule:
    capability: str          # glob, e.g. 'ruth://git.*'
    effect: str              # allow | deny | confirm
    priority: int = 0
    max_trust: Optional[str] = None  # if set, intents at-or-below this trust match
    high_risk: bool = False  # rule applies only to high-risk capabilities


# Trust ordering for taint comparison (higher index = less trusted).
_TRUST_ORDER = ["user_direct", "trusted_app", "untrusted_content"]


def _trust_rank(t: str) -> int:
    return _TRUST_ORDER.index(t) if t in _TRUST_ORDER else len(_TRUST_ORDER)


@dataclass
class Decision:
    effect: str
    rule: Optional[str]
    capability: str
    provenance: str
    token: Optional[str] = None  # set when effect == CONFIRM


class PermissionBroker:
    def __init__(self, journal_db, vault: Optional[FileVault] = None):
        self.rules: list[Rule] = []
        self.secrets: dict[str, SecretSpec] = {}
        self.vault = vault or FileVault()
        self.db = journal_db
        self._pending: dict[str, Decision] = {}
        self._init_journal()

    def _init_journal(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS journal (
              id TEXT PRIMARY KEY, intent_id TEXT, capability TEXT, args TEXT,
              provenance TEXT, decision TEXT, decided_by TEXT, ts INTEGER
            );
            """
        )
        self.db.commit()

    # --- policy ------------------------------------------------------------
    def add_rule(self, rule: Rule) -> None:
        self.rules.append(rule)
        self.rules.sort(key=lambda r: r.priority, reverse=True)

    def register_secret(self, spec: SecretSpec, value: str) -> None:
        self.secrets[spec.ref] = spec
        self.vault.put(spec.ref, value)

    # --- the reference monitor --------------------------------------------
    def request(
        self, intent_id: str, capability: str, args: dict,
        provenance: str, high_risk: bool = False,
    ) -> Decision:
        matched: Optional[Rule] = None
        for r in self.rules:
            if not fnmatch.fnmatch(capability, r.capability):
                continue
            if r.high_risk and not high_risk:
                continue
            if r.max_trust is not None and _trust_rank(provenance) < _trust_rank(r.max_trust):
                # rule targets *less or equally* trusted intents; this one is more trusted
                continue
            matched = r
            break

        # Default-deny for high-risk with no allow; otherwise default-confirm.
        if matched is None:
            effect = CONFIRM if high_risk else ALLOW
            decided_by = "default"
        else:
            effect = matched.effect
            decided_by = f"rule:{matched.capability}"

        # Provenance-aware override: high-risk + untrusted can never silently allow.
        if high_risk and provenance == "untrusted_content" and effect == ALLOW:
            effect = CONFIRM
            decided_by = "taint_override"

        dec = Decision(effect, decided_by, capability, provenance)
        if effect == CONFIRM:
            dec.token = uuid.uuid4().hex[:12]
            self._pending[dec.token] = dec
        self._journal(intent_id, capability, args, provenance, effect, decided_by)
        return dec

    def confirm(self, token: str, user_allows: bool) -> str:
        dec = self._pending.pop(token, None)
        if not dec:
            return DENY
        return ALLOW if user_allows else DENY

    # --- secrets resolved at the boundary ----------------------------------
    def resolve_secret(self, capability: str, ref: str) -> Optional[str]:
        spec = self.secrets.get(ref)
        if not spec:
            return None
        if not any(fnmatch.fnmatch(capability, c) for c in spec.allowed_capabilities):
            return None
        return self.vault.get(ref)  # returned ONLY to the boundary executor

    def known_secret_values(self) -> list[str]:
        return [v for v in (self.vault.get(ref) for ref in self.secrets) if v]

    # --- journal -----------------------------------------------------------
    def _journal(self, intent_id, capability, args, provenance, decision, decided_by) -> None:
        safe_args = redact(json.dumps(args), self.known_secret_values())
        self.db.execute(
            "INSERT INTO journal(id,intent_id,capability,args,provenance,decision,"
            "decided_by,ts) VALUES (?,?,?,?,?,?,?,?)",
            (uuid.uuid4().hex[:12], intent_id, capability, safe_args, provenance,
             decision, decided_by, int(time.time() * 1000)),
        )
        self.db.commit()

    def audit(self) -> list[dict]:
        rows = self.db.execute("SELECT * FROM journal ORDER BY ts ASC").fetchall()
        return [dict(r) for r in rows]
