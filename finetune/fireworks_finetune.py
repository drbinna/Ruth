"""Fireworks LoRA SFT driver for the RuthOS VLA.

Fireworks = supervised LoRA fine-tune + serving. Data is OpenAI-format JSONL
(see trajectories.py). Jobs run via the `firectl` CLI.

Prereqs:
    pip install fireworks-ai
    firectl signin                       # or: export FIREWORKS_API_KEY=...

Pipeline:
    1. export trajectories -> ruth_vla_sft.jsonl
    2. firectl create dataset
    3. firectl create sftj  (LoRA, base = UI-TARS if tunable, else upload LoRA)
    4. firectl deploy  (serverless or on-demand multi-LoRA)

NOTE on the base model: if UI-TARS-1.5-7B is listed Tunable:true on Fireworks,
tune it directly. If it is Tunable:false / Supports-Lora:true, train the LoRA
elsewhere (HUD GPUs or your own) and upload the adapter to Fireworks for
inference. Check `firectl list models` before assuming.
"""
from __future__ import annotations

import subprocess

BASE_MODEL = "accounts/fireworks/models/ui-tars-1p5-7b"   # verify exact id w/ `firectl list models`
DATASET_ID = "ruth-vla-traj"
OUTPUT_MODEL = "ui-tars-ruthos-lora"


def sh(cmd: list[str], dry: bool = True) -> str:
    line = " ".join(cmd)
    if dry:
        return f"[dry-run] {line}"
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def upload_dataset(jsonl_path: str, dry: bool = True) -> str:
    return sh(["firectl", "create", "dataset", DATASET_ID, jsonl_path], dry)


def launch_lora_sft(*, lora_rank: int = 16, epochs: int = 2, warm_start: str | None = None,
                    dry: bool = True) -> str:
    cmd = ["firectl", "create", "sftj",
           "--dataset", DATASET_ID,
           "--output-model", OUTPUT_MODEL,
           "--lora-rank", str(lora_rank),
           "--epochs", str(epochs)]
    if warm_start:                       # continued training from a prior LoRA
        cmd += ["--warm-start-from", warm_start]
    else:
        cmd += ["--base-model", BASE_MODEL]
    return sh(cmd, dry)


def deploy(serverless: bool = True, dry: bool = True) -> str:
    cmd = ["firectl", "deploy", OUTPUT_MODEL]
    cmd += ["--serverless"] if serverless else ["--on-demand"]
    return sh(cmd, dry)


if __name__ == "__main__":
    print(upload_dataset("/tmp/ruth_vla_sft.jsonl"))
    print(launch_lora_sft())
    print(deploy())
    print("\nSet RUTH_FIREWORKS_VLA to the deployed model id and point "
          "ruthd.perceive.vla.FireworksVLA at it.")
