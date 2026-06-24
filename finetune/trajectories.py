"""Export episodic UI trajectories -> Fireworks SFT JSONL.

The episodic tier of ruth.context IS the VLA training corpus. Each ui_action
record (screenshot + step + chosen action + outcome) becomes one OpenAI-format
chat example: system + user(image+step) -> assistant(structured action).

Fireworks SFT uses the OpenAI chat JSONL schema, so this file drops straight
into `firectl sftj create`.
"""
from __future__ import annotations

import json
from typing import Iterable

SYSTEM = (
    "You are a GUI grounding model. Given a screenshot and a step, output the "
    "single next action as JSON: {action, target, bbox}."
)


def record_to_example(rec: dict) -> dict:
    """One episodic ui_action record -> one OpenAI-format training example."""
    screenshot_url = rec["screenshot"]          # data: URI or file ref
    step = rec.get("step", "")
    action = {
        "action": rec["capability"].split("//")[-1],  # ui.click -> ui.click
        "target": rec.get("args", {}).get("target"),
        "bbox": rec.get("bbox"),
    }
    return {
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": screenshot_url}},
                {"type": "text", "text": step},
            ]},
            {"role": "assistant", "content": json.dumps(action)},
        ]
    }


def export_jsonl(records: Iterable[dict], out_path: str) -> int:
    n = 0
    with open(out_path, "w") as f:
        for rec in records:
            if rec.get("type") != "ui_action" or "screenshot" not in rec:
                continue
            # Only learn from actions that actually succeeded.
            if not str(rec.get("outcome", "")).startswith("allow"):
                continue
            f.write(json.dumps(record_to_example(rec)) + "\n")
            n += 1
    return n


if __name__ == "__main__":
    # Demo with a synthetic trajectory (real runs pull from ContextStore).
    sample = [{
        "type": "ui_action", "capability": "ruth://ui.click",
        "step": "click the Commit button", "screenshot": "data:image/png;base64,iVBOR...",
        "args": {"target": "Commit button"}, "bbox": [812, 410, 902, 440],
        "outcome": "allow:rule:ruth://ui.*",
    }]
    n = export_jsonl(sample, "/tmp/ruth_vla_sft.jsonl")
    print(f"wrote {n} examples -> /tmp/ruth_vla_sft.jsonl")
    print(open("/tmp/ruth_vla_sft.jsonl").read())
