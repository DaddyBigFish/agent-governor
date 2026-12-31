# 🧠 Agent Governor

**Make any AI agent stop overthinking and stop flooding your terminal — without making it dumber.**

One Python file. No dependencies. Works with any model, any harness, any OS.

---

## What it does (in one picture)

![Before vs After](docs/before-after.svg)

Same model, same question. The governor adds **one instruction** to every request: *"think deeply
internally, but show only the action, result, and next step — no 'let me / wait / hmm' narration."*
The model obeys. **59% fewer tokens**, clean terminal, no confusion loops. Intelligence unchanged.

---

## How it's wired (infrastructure)

![Infrastructure](docs/infrastructure.svg)

It's **one Python file running as 3 services**. You point your agent at the proxy (one `baseUrl`
change). The proxy instructs the cloud model on every request; a daemon learns from your logs and
self-tunes. Nothing is installed into the cloud — the control lives on your machine, in the traffic.

| Piece | What it does |
|---|---|
| **Proxy** (`:8701`) | Middleman: injects discipline into requests, filters filler from responses |
| **Watch daemon** | Reads your logs, detects "let me"/loops, self-tunes every 120s |
| **API** (`:8700`) | `/check`, `/apply-payload`, `/optimize-all`, `/self-tune` for any client |
| **Memory** (JSON) | Lessons + tuned params + baseline — persists across sessions |

---

## Install (30 seconds)

```bash
curl -fsSL https://raw.githubusercontent.com/DaddyBigFish/agent-governor/main/install.sh | bash
```

**Enforce it on your agent** (any OpenAI-compatible model API):
```bash
curl -fsSL https://raw.githubusercontent.com/DaddyBigFish/agent-governor/main/install.sh | bash -s -- \
     --upstream https://YOUR_MODEL_API/v1 --key-env YOUR_API_KEY_ENV
```
Then set your agent's `baseUrl` to `http://localhost:8701`. That's the whole setup.

> Manual: download `agent_governor.py`, run
> `python3 agent_governor.py install-all --upstream https://YOUR_MODEL_API/v1 --key-env YOUR_API_KEY_ENV`

---

## It keeps itself tuned (autonomous)

![Self-tuning](docs/self-tuning.svg)

Every 120s it analyzes your logs, compares the issue rate to a saved baseline, and **permanently
corrects drift** — more narration → tighten; cleaner → relax. Corrections persist, so it never
strays and keeps optimizing on its own.

---

## What's inside (the techniques, researched)

| Technique | Source | Effect |
|---|---|---|
| **NoWait** — suppress reflection tokens | arxiv 2506.08343 | −27–51% reasoning, no quality loss |
| **ThinkingCap** sampling | bottlecapai | temp 1.0 / top_p 0.95 / top_k 20 |
| **ThinkBrake** — stop at stable conclusion | holi-lab | don't overwrite a correct answer |
| **PUMA** — semantic redundancy early-exit | arxiv 2605.17672 | stop when reasoning converges |
| **Closed-loop control** — EMA + PD regulator | DeYuDaDa | steer when confused, retreat when clear |
| **Output discipline** | — | deep thinking internal, terse output |
| **Prompt de-coercion** | — | removes controlling/abusive language |

All combined in one file with persistent memory + a self-tuning loop.

---

## Quick command reference

```bash
python3 agent_governor.py install-all --upstream <API> --key-env <ENV>  # set up proxy
python3 agent_governor.py serve --port 8700                            # API server
python3 agent_governor.py proxy --port 8701 --upstream <API>           # enforcement proxy
python3 agent_governor.py tune-daemon --log <logfile> --interval 120   # auto self-tuning
python3 agent_governor.py self-tune --log <logfile>                    # one correction
python3 agent_governor.py optimize-all --log <logfile>                 # tune all params
python3 agent_governor.py engine-status                                # show memory + params
python3 agent_governor.py advise-level --task coding                   # low/high/xhigh advice
python3 agent_governor.py optimize-prompt --prompt <file>              # strip coercive language
```

---

## Design principles

- **Light touch, not a cage.** Nudges are information, not commands. Full creative freedom preserved.
- **No coercion.** The governor's own language is positive and collaborative — zero controlling/abusive terms.
- **Generic.** No system-specific paths; any model via `--upstream`; Linux/macOS/WSL.
- **Autonomous.** Watches, learns, self-corrects, persists — keeps itself tuned without you.
- **Honest.** Reduces *visible* output and reasoning verbosity; deep reasoning still happens internally.

---

## Files

```
agent_governor.py     ← the whole system (one file)
install.sh            ← one-line installer
nowait-governor.ts    ← optional pi-harness extension
watch_daemon.sh       ← auto-tuning daemon wrapper
docs/*.svg            ← the diagrams above
```

MIT licensed. Python 3.9+, standard library only.