# agent_governor.py — portable COMPREHENSIVE reasoning governor

## Install anywhere (generic — any OS, any AI, no system specifics)
**One file, Python 3.9+ stdlib only, no dependencies. Linux / macOS / Windows(WSL).**

```bash
# 1) one-line install (downloads the single script to ~/.agent-governor)
curl -fsSL https://raw.githubusercontent.com/DaddyBigFish/agent-governor/main/install.sh | bash

# 2) optional: enforce on ANY agent/harness via the proxy
curl -fsSL https://raw.githubusercontent.com/DaddyBigFish/agent-governor/main/install.sh | bash -s -- \
     --upstream https://YOUR_MODEL_API/v1 --key-env YOUR_API_KEY_ENV
#    then point your agent's baseUrl at http://localhost:8701
```
Manual: download `agent_governor.py`, then
`python3 agent_governor.py install-all --upstream https://YOUR_MODEL_API/v1 --key-env YOUR_API_KEY_ENV`.

- **Any model/provider**: set `--upstream` to your OpenAI-compatible API.
- **Cross-platform**: systemd if root+Linux, else a background process (no systemd required).
- **Autonomous**: `watch` learns from logs; `optimize-all` self-tunes; memory in `~/.agent_governor_memory.json`.
- **Replicable**: copy the one file anywhere, or use the curl installer. No system-specific paths.

## Replicate anywhere in seconds (3 ways)
**One self-contained stdlib file. No deps. Works with any AI model.**

1. **One-line install (any machine with the server reachable):**
   ```bash
   curl -s http://SERVER:8700/install.sh | bash -s -- AGENTS.md
   ```
   Downloads `agent_governor.py` + injects the authority directive into your config. Done.

2. **Paste-to-AI prompt (get any AI to implement it itself):**
   ```bash
   curl -s http://SERVER:8700/prompt        # or: python3 agent_governor.py prompt --server http://SERVER:8700
   ```
   Paste the returned text to any AI; it fetches the script, installs it, and wires it in.

3. **Zero-install hosted API (any AI just connects):**
   ```bash
   python3 agent_governor.py serve --host 0.0.0.0 --port 8700 --config AGENTS.md   # on the host
   ```
   Other AIs connect with `GovernorClient("http://SERVER:8700")` or plain HTTP — no install.
   The server centrally journals issues, tunes thresholds, and shares learned lessons across all
   connected AIs (collective learning), keeping their reasoning consistently under control.

**Local setup:** `python3 agent_governor.py setup --config AGENTS.md` (installs directive + quickstart).
**Manual:** copy the single file anywhere, then `python3 agent_governor.py install --config <config>`.

### Hosted API endpoints
| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | service check |
| GET | `/script` | the full single-file script (JSON `script`) |
| GET | `/install.sh` | one-line bash installer |
| GET | `/prompt` | paste-to-AI implementation prompt |
| GET | `/directive` | the binding config statement |
| GET | `/lessons` | learned reasoning lessons |
| GET | `/status` `/audit` `/effectiveness` | state / self-reflection / issue trend |
| POST | `/start` `/record` `/check` `/finish` | the reasoning loop |
| POST | `/optimize` | run the self-optimization cycle |
| POST | `/claim` `/verify` | optional evidence helpers (non-blocking) |

Add `?client=<id>` (GET) or `"client":"<id>"` (POST body) to isolate per-AI state.


Single file, **Python stdlib only** (3.9+, no deps, no network). Manages the full spectrum of
LLM-agent reasoning failures — not just loops. Drop it next to ANY agent config and wire it
around tool calls (import or CLI).

## Why
An agent loop (plan → tool → observe → repeat) has no natural stopping point. On a task it can't
quite finish it won't crash — it *looks busy forever* or *reasons badly*: retrying the same failing
call, bouncing A→B→A→B, over-researching, guessing, claiming unverified things, drifting off-goal,
or declaring "done" without checking. Step/cost counters stay under limits the whole time, because
**a stall is not a runaway**. Hard ceilings catch the runaway; this catches the rest.

Key loop-detection blind spot it fixes: exact hashing misses a stall whose observation carries a
fresh timestamp / id / counter each call. It **normalizes volatile fields** before hashing.

## What it manages (light-touch — advisory, preserves creativity)
| Category | Detects | Intervention |
|---|---|---|
| **Loop/thrash** | repeat-loop, oscillation, no-progress, stall | gentle nudge: consider a fresh approach |
| **"Let me" loops** | let-me-loop (same intention narrated repeatedly), hesitation-filler ("let me/hmm/actually wait" churn) | stop narrating, act decisively |
| **Safety net** | extreme-repeat, generous step/time ceiling | the ONLY hard stop (anti-runway) |

It deliberately does NOT cap research, judge decisions as "guessing", police claims, gate "done",
or track goal-drift/anchoring — those restrictive rules backfire (limit creativity, cause meta-loops
and hallucinated compliance). Nudges are INFORMATION, not commands; you keep full creative freedom.
It journals issues and **continually self-optimizes** (tunes thresholds, writes lessons to config),
and emits a gentle **self-audit checklist**. Use `narrate(text)` to feed it your inner monologue so
it can catch "let me" loops; state intentions once, then act.

## NoWait — reasoning-commentary suppression (generic, any model)
Based on **NoWait (arxiv 2506.08343)**: reflection tokens ("wait/hmm/let me/alternatively/maybe/
verify/again") trigger redundant re-thinking; suppressing them cuts chain-of-thought **27–51% with
no quality loss**. Built generically into the script:

```python
import agent_governor as ag
# 1) build a logit_bias map for YOUR model's tokenizer (HF tokenizer.json)
bias = ag.gen_nowait_tokens(tokenizer_path="tokenizer.json", conservative=True)
# 2) rewrite ANY OpenAI-style request payload right before sending it
payload = ag.apply_nowait(payload, logit_bias=bias, thinking_budget=4096)
```
- `gen_nowait_tokens(tokenizer_path=... | vocab=..., conservative=True)` → `{token_id: -100}`.
  **conservative=True** bans only pure filler (hmm/uh/um/let me) — safe globally. `False` bans the
  full keyword list (check/verify/but/now…) — use ONLY where reasoning is separated from answers.
- `apply_nowait(payload, logit_bias, thinking_budget)` injects the concise directive into the system
  message + applies logit_bias + caps thinking_budget. Idempotent; preserves user messages.
- CLI: `nowait-tokens --tokenizer <path> [--full] [--out <file>]`, `nowait-payload --payload <json|->`,
  `nowait-directive`. API: `POST /nowait-payload`, `POST /nowait-tokens`, `GET /nowait-directive`.
- A ready pi extension (`nowait-governor.ts`) wires this into pi's `before_provider_request` hook.

Output-side cleaning complements it: `strip_preamble()` removes "let me…" announcement sentences,
`decisive_rewrite()` converts narration to direct action, and `self-fix`/`watch` learn from the log.

## Wire into any agent (import)
```python
from agent_governor import Governor
gov = Governor(state_path=".governor.json")          # persists across calls/processes
gov.start_task("fix login bug", done_criteria="all tests pass",
               max_steps=40, max_minutes=30, max_retries=3)
gov.research("why does login fail", "session token expires early")
gov.decide("extend token TTL", rationale="evidence: expires 5s vs 30s expected")
gov.act("edit config", "TTL=1800", progress=True)
gov.claim("all tests pass")                          # unverified -> flagged
gov.verify("all tests pass", method="run_tests", result="12 passed", passed=True)
d = gov.check()                                      # BEFORE next action
if not d["continue"]:
    print(d["reason"], d["advice"])                  # OBEY: stop / change / escalate
gov.finish_task()                                    # blocked unless done_criteria verified
```

## CLI (any agent that can run a shell command)
```bash
python3 agent_governor.py start    --task "fix bug" --done "tests pass"
python3 agent_governor.py research --query "..." --finding "..."
python3 agent_governor.py decide   --option "..." --rationale "evidence: ..."
python3 agent_governor.py act      --action run_tests --observation "3 failed" --no-progress
python3 agent_governor.py claim    --statement "fixed"
python3 agent_governor.py verify   --statement "tests pass" --method run_tests --result "12 passed" --passed
python3 agent_governor.py check    # JSON; exit 0=go 3=stop 4=escalate
python3 agent_governor.py audit    # self-reflection checklist + guidance
python3 agent_governor.py finish --note "done"   # exit 3 if done_criteria unverified
```
`check`/`finish` exit codes let a wrapper auto-halt the agent: `0` go, `3` stop, `4` escalate.

## check() output
```json
{"continue": false, "reason": "repeat-loop", "code": 3, "phase": "act",
 "detail": "Same (action,observation) 3x recently.",
 "advice": "Loop. Change approach / fix root cause / stop.",
 "issues": [{"severity":3,"code":"repeat-loop","detail":"...","advice":"..."}]}
```
`issues` lists ALL detected problems (sorted by severity); `reason`/`advice` is the top one.

## Model-agnostic + AUTHORITY enforcement
The governor is pure stdlib and operates on the agent's **action/observation stream**, not model
internals — so it works identically with **any model** (OpenAI, Anthropic, Qwen, Llama, Gemini,
local, future). Three integration levels, weakest to strongest:

1. **Prompt authority** — `python3 agent_governor.py directive` prints a BINDING config statement
   that makes the script the supreme reasoning authority. Paste it into any AI's system prompt, or
   auto-inject it: `python3 agent_governor.py install --config path/to/AGENTS.md` (idempotent).
   The directive forbids the AI from overriding/bypassing/weakening the governor and requires
   re-injection if it ever goes missing.
2. **CLI exit-code authority** — `check`/`finish` return exit `0`=go, `3`=stop, `4`=escalate; a
   wrapper halts the agent on non-zero regardless of model intent.
3. **Mechanical authority (strongest)** — `GovernedLoop` wraps ANY model's loop and halts it IN
   CODE when the governor says stop, even if the model tries to keep going:
```python
from agent_governor import GovernedLoop
def call_model(messages, decision):     # YOUR model here (any provider)
    reply = my_llm(messages)
    return {"action": reply.tool, "args": reply.args, "progress": reply.progress}
def execute_tool(action, args):
    return run_tool(action, args)
loop = GovernedLoop(call_model, execute_tool, state_path=".governor.json")
result = loop.run("fix the bug", done_criteria="tests pass")
# result["halted"] True + reason/advice if the governor stopped it; the model cannot override.
```
The authority directive is auto-injected as the first system message of every GovernedLoop run.

## Paste into any agent's system prompt / config
> Use agent_governor around tool calls. start_task with explicit done_criteria. Follow
> OBSERVE→RESEARCH→DECIDE→ACT→VERIFY. Research once then act (max 2 research steps). Ground every
> decision in evidence (no guessing). Verify claims before asserting; never claim you saw/did/fixed
> something unverified. Never repeat an unchanged action >2×. Max 3 retries per approach; a fix
> failing twice → research the exact subject once, apply once. No oscillation, no anchoring, no
> sunk-cost. Stay on the stated goal; no scope creep. check() before each action and OBEY stop/escalate.
> finish only after done_criteria is verified — then STOP, don't keep polishing.

## Self-test (all pathologies)
```bash
python3 - <<'PY'
import agent_governor as ag
def f():
    g=ag.Governor(); g.start_task('fix bug',done_criteria='tests pass',max_steps=100); return g
g=f(); [g.act('poll',f'GPU 0% ts=2026-12-31T10:00:0{i} id=a{i}') for i in range(4)]; assert g.check()['reason']=='repeat-loop'
g=f(); [g.act('x','broken',progress=False) for _ in range(3)]; assert g.check()['reason']=='no-progress'
g=f(); [g.research('q','f') for _ in range(3)]; assert g.check()['reason']=='analysis-paralysis'
g=f(); g.decide('X',''); assert any(i['code']=='guessing' for i in g.check()['issues'])
g=f(); g.claim('fixed'); assert any(i['code']=='unverified-claim' for i in g.check()['issues'])
g=f(); assert g.finish_task()['blocked']=='false-done'
g=f(); g.research('q','f'); g.decide('X','evidence'); g.act('a','ok',progress=True); g.verify('tests pass','m','ok',True)
assert g.check()['continue'] and g.finish_task()['finished']
print("ALL REASONING GUARDS PASS")
PY
```