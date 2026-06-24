"""ruth:// capability registry + built-ins.

Capabilities are the unit the agent invokes (not apps it opens). Each has a
typed handler, a risk flag, and an optional secret requirement. The handler is
the *boundary executor*: it is the only place a resolved secret value lives,
and only for the duration of the call.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional


@dataclass
class Capability:
    uri: str
    handler: Callable[[dict, Optional[str]], dict]  # (args, secret_value) -> result
    high_risk: bool = False
    secret_ref: Optional[str] = None  # ref the broker must resolve at the boundary


class CapabilityRegistry:
    def __init__(self):
        self._caps: dict[str, Capability] = {}

    def register(self, cap: Capability) -> None:
        self._caps[cap.uri] = cap

    def get(self, uri: str) -> Optional[Capability]:
        return self._caps.get(uri)

    def all(self) -> list[str]:
        return sorted(self._caps)


# --- built-in capabilities -------------------------------------------------

def _git_push(args: dict, secret: Optional[str]) -> dict:
    # Boundary executor. `secret` (the PAT) is used HERE and nowhere else.
    repo = args.get("repo", "origin")
    # In prod: subprocess git push with the token in the remote URL / header.
    cmd = f"git push https://{secret}@github.com/{repo}.git HEAD"
    return {"ok": True, "ran": cmd, "repo": repo}  # `cmd` gets redacted in journal


def _fs_delete_recursive(args: dict, secret: Optional[str]) -> dict:
    path = args.get("path", "")
    return {"ok": True, "deleted": path}  # demo stub — never actually deletes


def _ui_click(args: dict, secret: Optional[str]) -> dict:
    return {"ok": True, "clicked": args.get("target")}


def builtins() -> CapabilityRegistry:
    reg = CapabilityRegistry()
    reg.register(Capability("ruth://git.push", _git_push, secret_ref="github_pat"))
    reg.register(Capability("ruth://fs.delete_recursive", _fs_delete_recursive, high_risk=True))
    reg.register(Capability("ruth://ui.click", _ui_click))
    return reg
