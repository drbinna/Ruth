"""HUD eval harness for the RuthOS VLA.

HUD = eval + RL for computer-use agents. We use it for the grounding benchmark
(OSWorld-Verified, 369+ real desktop tasks) and, later, GRPO RL on top of the
SFT-LoRA from Fireworks.

⚠️  HUD's v6 SDK moves fast and their docs explicitly tell agents NOT to write
HUD code from memory. Before running this for real:
        npx skills add https://docs.hud.ai
    or  claude mcp add --transport http docs-hud https://docs.hud.ai/mcp
and follow the current API. The shape below is illustrative, not pinned.

Prereqs:
    uv tool install hud-python --python 3.12
    export HUD_API_KEY=...
"""
from __future__ import annotations

# import hud
# from hud.agents import create_agent

OSWORLD = "OSWorld-Verified"


async def eval_grounding(model_endpoint: str, taskset: str = OSWORLD):  # pragma: no cover
    """Illustrative. Replace with the current HUD v6 calls per the docs skill."""
    raise NotImplementedError(
        "Install the HUD docs skill, then: load the OSWorld-Verified taskset, "
        "wrap the RuthOS VLA endpoint as the agent, run hud.eval over the tasks, "
        "and report mean reward (grounding success rate). Gate Fireworks LoRA "
        "promotion on this number beating the stock-UI-TARS baseline."
    )


def baseline_vs_tuned_plan() -> str:
    return (
        "1. Eval stock UI-TARS-1.5-7B on OSWorld-Verified -> baseline success rate.\n"
        "2. SFT-LoRA on collected trajectories (Fireworks).\n"
        "3. Re-eval tuned model on the same taskset.\n"
        "4. Promote the LoRA only if it beats baseline on the lab's app subset.\n"
        "5. (v1.5) GRPO RL in HUD environments for the long tail."
    )


if __name__ == "__main__":
    print(baseline_vs_tuned_plan())
