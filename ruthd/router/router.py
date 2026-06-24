"""ruth.router — planning + the egress boundary.

Decides per intent/step which model runs and whether anything may leave the
machine. This is "the OS owns what leaves the machine" made enforceable.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Route:
    target: str       # 'local' | 'cloud'
    egress_allowed: bool
    reason: str


class ModelRouter:
    """Four hard rules. Static in v1; cost/latency-aware later."""

    def route(
        self,
        *,
        is_perception: bool = False,
        has_pixels: bool = False,
        touches_secret_scope: bool = False,
        is_hard_planning: bool = False,
    ) -> Route:
        # Rule 1: screen pixels → local VLA only, never cloud.
        if has_pixels:
            return Route("local", False, "rule1: pixels never leave the machine")
        # Rule 3: perception/action loop → local always (latency).
        if is_perception:
            return Route("local", False, "rule3: perception loop is local")
        # Rule 2: anything reading secret-scoped context → local only.
        if touches_secret_scope:
            return Route("local", False, "rule2: secret-scoped context stays local")
        # Rule 4: hard planning over non-secret context → cloud allowed.
        if is_hard_planning:
            return Route("cloud", True, "rule4: non-secret planning may use cloud")
        return Route("local", False, "default: local")
