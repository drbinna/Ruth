"""Secret vault for ruth.broker.

Secret *values* never enter the agent's context window. They live here, keyed by
ref, and are resolved by the broker at the action boundary, then redacted in the
journal.

Backends:
  - KeychainVault: OS keychain via `keyring` (macOS Keychain / Windows DPAPI /
    libsecret). Use in production.
  - FileVault: DEV ONLY. Obfuscated-at-rest local file. NOT real encryption.
"""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from typing import Optional

REDACTED = "[REDACTED]"


@dataclass
class SecretSpec:
    ref: str
    scope: str                      # e.g. 'secret:github'
    allowed_capabilities: list[str] # which ruth:// caps may resolve it


class FileVault:
    """DEV backend. Replace with KeychainVault in prod."""

    def __init__(self, path: str = "/tmp/ruth_vault.json"):
        self.path = path
        if not os.path.exists(path):
            self._save({})

    def _load(self) -> dict:
        with open(self.path) as f:
            return json.load(f)

    def _save(self, data: dict) -> None:
        with open(self.path, "w") as f:
            json.dump(data, f)

    def put(self, ref: str, value: str) -> None:
        data = self._load()
        data[ref] = base64.b64encode(value.encode()).decode()  # obfuscation only
        self._save(data)

    def get(self, ref: str) -> Optional[str]:
        data = self._load()
        raw = data.get(ref)
        return base64.b64decode(raw).decode() if raw else None


class KeychainVault:
    """Production backend. Requires `keyring`."""

    SERVICE = "ruthos"

    def __init__(self):
        import keyring  # noqa: F401  (lazy; only needed in prod)
        self._keyring = keyring

    def put(self, ref: str, value: str) -> None:
        self._keyring.set_password(self.SERVICE, ref, value)

    def get(self, ref: str) -> Optional[str]:
        return self._keyring.get_password(self.SERVICE, ref)


def redact(text: str, secrets: list[str]) -> str:
    """Replace any secret value appearing in text with [REDACTED]."""
    for s in secrets:
        if s:
            text = text.replace(s, REDACTED)
    return text
