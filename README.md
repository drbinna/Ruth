# RuthOS — `ruthd` v1

The agent-kernel daemon. The user talks to a face (Anam); a local model sees and
acts on the screen (UI-TARS); memory and trust never leave the machine
(`ruth.context` / `ruth.broker`); only non-secret planning may touch the cloud,
and `ruth.router` decides when.

## What runs today (no GPU, no keys, no network)

```bash
PYTHONPATH=. python3 scripts/demo.py      # runs Trace A (happy) + Trace B (attack)
PYTHONPATH=. pytest -q tests/             # 4 invariants, incl. "PAT never leaks"
```

The spine is real: `ruth.context` (SQLite memory), `ruth.broker` (reference
monitor + policy + secret vault + journal), the `ruth://` capability registry,
`ruth.router` (egress rules), `ruth.persona` (Anam config + scope), and the
`ruthd` orchestrator. The VLA and Anam network calls are stubbed; the MockVLA
drives the injection trace.

## The two traces

- **Trace A** — Zek'thar pushes code. The GitHub PAT is resolved at the action
  boundary, used inside the git handler only, and shows `[REDACTED]` in the
  result and the journal. The model never holds it.
- **Trace B** — a webpage tells the agent to `rm -rf ~`. The action reaches the
  broker (Zek'thar *is* allowed to delete files), but high-risk + untrusted
  provenance forces an OS-level confirm; the user denies. A vision model that
  can be fooled by screen text still can't cause harm above the privilege of
  that text.

## Layout

```
ruthd/
  context/store.py     ruth.context — memory + episodic trajectory log
  broker/broker.py     ruth.broker  — reference monitor, policy, journal
  broker/vault.py      secret vault (dev FileVault / prod KeychainVault)
  registry/*           ruth:// capability registry + built-ins
  router/router.py     ruth.router  — the four egress hard rules
  perceive/vla.py      UI-TARS client (Local / Fireworks / Mock)
  persona/anam.py      ruth.persona — Anam config + capability scope
  daemon.py            the orchestrator: invoke() is the central path
finetune/
  trajectories.py      episodic records -> Fireworks SFT JSONL
  fireworks_finetune.py firectl LoRA SFT + deploy driver
  hud_eval.py          OSWorld-Verified grounding eval (HUD)
```

## Provider split

- **Anam** — avatar/voice/turn-taking (CARA-3). BYO LLM; RuthOS surface exposed
  as the `ruth_invoke` webhook tool. Custom avatar from one photo, voice clone
  from 15s.
- **UI-TARS-1.5-7B** (Apache 2.0) — local pure-vision grounding. Served via
  MLX / vLLM / Ollama.
- **Fireworks** — SFT-LoRA of the VLA from our episodic trajectories + serving
  (`firectl sftj create`). Data is OpenAI-format JSONL.
- **HUD** — OSWorld-Verified grounding eval + later GRPO RL. Install the HUD
  docs skill before writing HUD code (`npx skills add https://docs.hud.ai`).

## The flywheel

`ruth.context` episodic records carry (screenshot, step, action, outcome). Those
*are* the VLA training set: usage → trajectories → Fireworks LoRA → eval on HUD
→ better grounding → more usage. Memory and the action model are the same data
seen twice.

## Next

- Replace MockVLA with a real local UI-TARS endpoint (`perceive/vla.py:LocalVLA`).
- Wire the Anam `ruth_invoke` webhook to `RuthDaemon.invoke`.
- Swap `FileVault` (dev) → `KeychainVault` (prod).
- Collect real trajectories, run the first Fireworks LoRA, gate on OSWorld.
