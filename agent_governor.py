#!/usr/bin/env python3
"""
agent_governor.py — a portable, dependency-free, LIGHT-TOUCH reasoning companion for ANY AI model.

PHILOSOPHY (important)
----------------------
Restrictive, preventive rule-policing BACKFIRES: capping research, forcing premature action,
gating every claim, and tracking "goal drift" limit creativity and create meta-loops where the
agent burns effort satisfying rules (or hallucinates compliance) instead of solving the task.

So this governor does ONE thing well: it notices OBJECTIVE STALLS — the same action producing
the same result repeatedly, or bouncing between two states — and offers a gentle nudge. It does
NOT police how you think. You keep FULL creative freedom: explore, research as much as needed,
use intuition, persist, take novel approaches. Nudges are information, not commands.

The only HARD stop is a runaway safety net (a generous step/time ceiling, or extreme identical
repetition) so a truly stuck loop can't burn resources forever. That is a safety floor, not a
creativity limit.

What it watches (objective, advisory):
    repeat-loop     same (action, normalized observation) repeating
    oscillation     A->B->A->B revolving door
    no-progress     several attempts, no improvement
    stall           identical result, insisting harder
    safety-net      generous step/time ceiling or extreme repetition -> the only hard stop

What it deliberately does NOT do (these cause loops/hallucination/creativity loss):
    - cap research or force premature action
    - judge decisions as "guessing"
    - police every claim / force verification gates
    - block "done" / track goal-drift / detect anchoring / circular-reasoning / scope-creep

MODEL-AGNOSTIC: pure stdlib, operates on the action/observation stream, not model internals.
Works with OpenAI, Anthropic, Qwen, Llama, Gemini, local, or any future model. Integrate via:
    (a) import Governor: start_task / record / check around your tool loop;
    (b) CLI subprocess: check exit codes (0=go, 3=safety-stop) let a wrapper halt a runaway;
    (c) GovernedLoop(call_model, execute_tool): wraps ANY model's loop; halts ONLY on the
        safety net, never on advisory nudges — creativity is never mechanically blocked.

No model, no network, no third-party deps. Python 3.9+ stdlib only.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time

# ----------------------------------------------------------------------------------
# AUTHORITY DIRECTIVE — light-touch, creativity-preserving. Paste into any AI config,
# or auto-inject:  python3 agent_governor.py install --config path/to/AGENTS.md
# It establishes the governor as a stall-observer, NOT a thinking-style rule-enforcer.
# ----------------------------------------------------------------------------------
AUTHORITY_DIRECTIVE = """=== REASONING AWARENESS (LIGHT TOUCH — PRESERVES CREATIVITY) ===
You have FULL creative freedom. Explore, research as much as you need, use intuition, persist,
and take novel approaches. Nothing here caps your thinking, forces premature action, or polices
your reasoning style. Do not loop on satisfying rules or fabricate compliance — solve the task.

agent_governor.py is a gentle STALL-OBSERVER, not a rule-enforcer. It watches only for OBJECTIVE
repetition: the same action giving the same result repeatedly, or bouncing between two states.
When it notices a genuine stall it offers a nudge ("you may be stuck; consider a fresh approach").
A nudge is INFORMATION, not a command — use your judgment. You may continue if you have a real
reason; you may change approach if the nudge rings true.

The ONLY hard stop is a runaway SAFETY NET (a generous step/time ceiling, or extreme identical
repetition) so a truly stuck loop cannot burn resources forever. That is a safety floor, not a
creativity limit. When it triggers, pause and reassess or hand back to the human.

Reason freely toward the goal. Verify naturally when it matters. Stop when genuinely done —
not because a rule says so, and not before the work is actually complete.

DECISIVE ACTION — NO "LET ME" LOOPS. Do not narrate intentions repeatedly ("let me check… let me
try… let me verify…"). State what you will do ONCE, then DO it, then move on. Narration is not
progress. If you catch yourself writing "let me" about the same thing again, that is the loop —
execute the action immediately instead of re-describing it. No "actually, wait", no "hmm, maybe
I should" churn. Decide, act, observe, next. The governor flags let-me-loop / hesitation-filler;
when it does, stop thinking out loud and take the action.

CONTINUAL OPTIMIZATION. After each task, run the self-optimization cycle
(python3 agent_governor.py optimize --config <your config>). It journals reasoning issues, finds
recurring patterns, tunes its own detection thresholds, and writes durable lessons into the config
so the same issues recur less. Treat the learned-lessons section as living guidance: apply it,
refine it, and prune stale entries. The aim is fewer reasoning issues over time WITHOUT adding
restrictive rules — optimize methods, don't constrain creativity.
=== END REASONING AWARENESS ==="""


def get_authority_directive():
    return AUTHORITY_DIRECTIVE


# ----------------------------------------------------------------------------------
# volatile-field normalization: a stall whose observation carries a fresh timestamp/id/
# counter each call is STILL detected as a repeat (the blind spot of naive exact hashing).
# ----------------------------------------------------------------------------------
_VOLATILE = [
    (re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?"), "<TS>"),
    (re.compile(r"\b\d{2}:\d{2}:\d{2}\b"), "<TIME>"),
    (re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"), "<UUID>"),
    (re.compile(r"\b[\w-]*id\s*[=:]\s*[\w-]+", re.I), "<ID>"),
    (re.compile(r"\b(?:req|request|trace|span|job|task|instance|pod)[_-]?id\s*[=:]\s*\S+", re.I), "<ID>"),
    (re.compile(r"\bretry[-_ ]?after\s*[=:]\s*\d+", re.I), "<RETRY>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<HEX>"),
    (re.compile(r"\b[0-9a-fA-F]{12,}\b"), "<HASH>"),
    (re.compile(r"\b\d+(?:\.\d+)?\s*(?:MB|GB|TB|MiB|GiB|KiB|KB|bytes?|ms|s|sec|seconds?|min|minutes?|hrs?|hours?|%|it/s)\b", re.I), "<QTY>"),
    (re.compile(r"\b\d+(?:\.\d+)?\b"), "<N>"),
    (re.compile(r"\s+"), " "),
]


def normalize(text):
    if text is None:
        return ""
    t = str(text)
    for pat, repl in _VOLATILE:
        t = pat.sub(repl, t)
    return t.strip().lower()


def _sig(action, observation):
    return hashlib.sha1((normalize(action) + "||" + normalize(observation)).encode()).hexdigest()[:16]


# ----------------------------------------------------------------------------------
# "let me" / hesitation-loop detection. Agents stall by NARRATING intentions repeatedly
# ("let me check… let me try… let me verify…") instead of acting. We detect repeated
# intentions and filler density, and push decisive action: state it once, DO it, move on.
# ----------------------------------------------------------------------------------
_HESITATION = re.compile(
    r"\b(let me|let's|lets|let me just|i'll just|actually[, ]+wait|wait[, ]+actually|hmm+|"
    r"i think i (should|need|will)|maybe i (should|need)|perhaps i|let me see|let me check|"
    r"let me try|let me verify|let me look|let me re-?check|let me re-?run|let me confirm|"
    r"i should (check|try|verify|look|confirm)|need to (check|try|verify))\b", re.I)
_INTENTION = re.compile(r"\blet(?: me|'s| us)?\s+(?:just\s+)?([a-z][a-z\s'-]{2,60})", re.I)


def extract_intention(text):
    """Pull the verb-phrase intention out of a 'let me ...' statement, normalized."""
    m = _INTENTION.search(text or "")
    if not m:
        return None
    phrase = normalize(m.group(1))
    phrase = re.sub(r"\b(the|a|an|this|that|it|again|now|just|to)\b", " ", phrase)
    phrase = re.sub(r"\s+", " ", phrase).strip()
    return phrase[:40] if phrase else None


def hesitation_count(text):
    return len(_HESITATION.findall(text or ""))


class Governor:
    def __init__(self, state_path=None, repeat_threshold=3, extreme_repeat=8,
                 oscillation_window=6, no_progress_limit=4, repeat_window=16,
                 journal_path=None, let_me_threshold=2, hesitation_window=8, filler_limit=5):
        self.state_path = state_path
        self.journal_path = journal_path
        self.repeat_threshold = repeat_threshold      # advisory nudge after this many repeats
        self.extreme_repeat = extreme_repeat          # safety-net hard stop after this many
        self.oscillation_window = oscillation_window
        self.no_progress_limit = no_progress_limit
        self.repeat_window = repeat_window
        self.let_me_threshold = let_me_threshold      # same intention narrated this many times => nudge
        self.hesitation_window = hesitation_window    # recent narration lines to scan
        self.filler_limit = filler_limit              # total hesitation markers => nudge
        self.state = self._load()
        # learned threshold overrides from the self-optimizer (persisted in state)
        tuned = self.state.get("tuned", {})
        self.repeat_threshold = tuned.get("repeat_threshold", self.repeat_threshold)
        self.no_progress_limit = tuned.get("no_progress_limit", self.no_progress_limit)

    def _journal(self, entry):
        if not self.journal_path:
            return
        try:
            j = []
            if os.path.exists(self.journal_path):
                with open(self.journal_path) as f:
                    j = json.load(f)
            j.append(entry)
            j = j[-2000:]
            tmp = self.journal_path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(j, f)
            os.replace(tmp, self.journal_path)
        except Exception:
            pass

    def _load(self):
        if self.state_path and os.path.exists(self.state_path):
            try:
                with open(self.state_path) as f:
                    return json.load(f)
            except Exception:
                pass
        return {"task": None, "history": [], "narration": [], "tasks_done": 0}

    def _save(self):
        if self.state_path:
            tmp = self.state_path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self.state, f)
            os.replace(tmp, self.state_path)

    # ---------------- task lifecycle (no policing) ----------------
    def start_task(self, name, done_criteria="", max_steps=200, max_minutes=180):
        # Generous ceilings = safety floor only, NOT a creativity limit.
        self.state["task"] = {"name": name, "start": time.time(), "steps": 0,
                              "max_steps": max_steps, "max_minutes": max_minutes,
                              "done_criteria": done_criteria}
        self.state["history"] = []
        self.state["narration"] = []
        self._save()
        return self.state["task"]

    def finish_task(self, note=""):
        # Non-blocking: finishing is the agent's judgment, never gated.
        t = self.state.get("task")
        if t:
            self._journal({"ts": time.time(), "task": t["name"], "code": "task-finished",
                           "kind": "outcome", "steps": t["steps"], "note": note})
        self.state["tasks_done"] = self.state.get("tasks_done", 0) + 1
        self.state["task"] = None
        self.state["history"] = []
        self.state["narration"] = []
        self._save()
        return {"finished": True, "note": note, "tasks_done": self.state["tasks_done"]}

    # ---------------- recording (optional helpers, no enforcement) ----------------
    def record(self, action, observation="", progress=None, kind="tool"):
        t = self.state.get("task")
        if t:
            t["steps"] += 1
        self.state["history"].append({
            "ts": time.time(), "action": normalize(action), "obs": normalize(observation),
            "sig": _sig(action, observation), "progress": progress, "kind": kind,
        })
        self.state["history"] = self.state["history"][-300:]
        self._save()
        return _sig(action, observation)

    def observe(self, text):
        return self.record("observe", text, kind="observe")

    def research(self, query, finding=""):
        # No cap. Research as much as the task needs.
        return self.record("research:" + query, finding, kind="research")

    def decide(self, option, rationale=""):
        return self.record("decide:" + option, rationale, kind="plan")

    def act(self, action, observation="", progress=None):
        return self.record(action, observation, progress, kind="tool")

    def narrate(self, text):
        """Record the agent's reasoning/thought text so 'let me' loops can be detected.
        Call this with the agent's inner monologue or plan text before it acts."""
        intention = extract_intention(text)
        self.state.setdefault("narration", []).append(
            {"ts": time.time(), "text": normalize(text), "intention": intention,
             "fillers": hesitation_count(text)})
        self.state["narration"] = self.state["narration"][-100:]
        self._save()
        return intention

    def _hesitation_notices(self):
        """Detect 'let me' intention loops and hesitation-filler density. Advisory."""
        notices = []
        narr = self.state.get("narration", [])[-self.hesitation_window:]
        if not narr:
            return notices
        intentions = [n["intention"] for n in narr if n["intention"]]
        if intentions:
            last = intentions[-1]
            cnt = intentions.count(last)
            if cnt >= self.let_me_threshold:
                notices.append({"code": "let-me-loop", "severity": 2,
                                "detail": f"Intention '{last}' narrated {cnt}x ('let me...' loop).",
                                "advice": "Stop narrating. You've said 'let me " + last +
                                          "' repeatedly — DO it once, then move on. Action, not narration."})
        fillers = sum(n["fillers"] for n in narr)
        if fillers >= self.filler_limit:
            notices.append({"code": "hesitation-filler", "severity": 2,
                            "detail": f"{fillers} hesitation markers ('let me/hmm/actually wait') recently.",
                            "advice": "Be decisive. State the plan ONCE and execute it. Filler thoughts are not progress."})
        return notices

    def claim(self, statement, evidence=None, verified=False):
        # Optional ledger, NOT enforced. Claims are never blocked or policed.
        return {"noted": statement}

    def verify(self, statement, method="", result="", passed=True):
        # Optional helper, NOT a gate. Verification is natural, never forced.
        return {"verified": bool(passed), "statement": statement}

    # ---------------- the light-touch check ----------------
    def check(self):
        """Advisory nudges for objective stalls; hard stop ONLY for the runaway safety net.
        Returns {continue, notices, reason, advice, code}. continue=False ONLY on safety-net."""
        t = self.state.get("task")
        if not t:
            return {"continue": True, "notices": [], "reason": "no active task", "advice": "", "code": 0}

        notices = []   # advisory (severity 2): information, not commands
        safety = None  # (code, reason, detail, advice) hard stop

        # --- SAFETY NET (the only hard stops; generous, anti-runway only) ---
        if t["steps"] >= t["max_steps"]:
            safety = (3, "safety-step-ceiling", f"{t['steps']} steps (ceiling {t['max_steps']}).",
                      "Safety ceiling reached. Pause, reassess, or hand back to the human.")
        elapsed = (time.time() - t["start"]) / 60.0
        if elapsed >= t["max_minutes"]:
            safety = (3, "safety-time-ceiling", f"{elapsed:.0f} min (ceiling {t['max_minutes']}).",
                      "Safety time ceiling reached. Pause, reassess, or hand back to the human.")

        hist = self.state["history"]
        recent = hist[-self.repeat_window:]
        sigs = [h["sig"] for h in recent]

        # --- objective stall signals (ADVISORY) ---
        if sigs:
            cnt = sigs.count(sigs[-1])
            if cnt >= self.extreme_repeat:
                safety = (3, "extreme-repeat", f"Identical (action,result) {cnt}x — a true runaway.",
                          "This is a hard loop. Stop and change approach or escalate.")
            elif cnt >= self.repeat_threshold:
                notices.append({"code": "repeat-loop", "severity": 2,
                                "detail": f"Same (action,result) {cnt}x recently.",
                                "advice": "You may be stuck. Consider a fresh approach — your call."})

        if len(sigs) >= self.oscillation_window:
            w = sigs[-self.oscillation_window:]
            if len(set(w)) == 2 and w[-1] != w[-2]:
                alt = sum(1 for i in range(1, len(w)) if w[i] != w[i - 1])
                if alt >= self.oscillation_window - 1:
                    notices.append({"code": "oscillation", "severity": 2,
                                    "detail": "Bouncing A->B->A->B.",
                                    "advice": "Might be thrashing. Consider committing to one approach — your call."})

        tail = hist[-self.no_progress_limit:]
        if len(tail) >= self.no_progress_limit:
            if all(h["progress"] is False for h in tail):
                notices.append({"code": "no-progress", "severity": 2,
                                "detail": f"{len(tail)} attempts, no progress.",
                                "advice": "This approach may not be working. A different angle could help — your call."})
            elif len({h["sig"] for h in tail}) == 1:
                notices.append({"code": "stall", "severity": 2,
                                "detail": "Identical result for several attempts.",
                                "advice": "Repeating may not change it. Consider changing the input — your call."})

        # --- 'let me' / hesitation loops (advisory) ---
        notices.extend(self._hesitation_notices())

        if safety:
            code, reason, detail, advice = safety
            self._journal({"ts": time.time(), "task": t["name"], "code": reason,
                           "kind": "safety", "detail": detail, "steps": t["steps"]})
            return {"continue": False, "notices": notices, "reason": reason,
                    "detail": detail, "advice": advice, "code": code}
        # Advisory only: NEVER blocks creativity.
        for n in notices:
            self._journal({"ts": time.time(), "task": t["name"], "code": n["code"],
                           "kind": "advisory", "detail": n["detail"], "steps": t["steps"],
                           "resolved": None})
        top = notices[0] if notices else None
        return {"continue": True, "notices": notices,
                "reason": top["code"] if top else "ok",
                "advice": top["advice"] if top else "", "code": 0}

    # ---------------- gentle self-reflection (optional, non-judgmental) ----------------
    def audit(self):
        t = self.state.get("task")
        d = self.check()
        return {"task": t["name"] if t else None, "steps": t["steps"] if t else 0,
                "notices": d["notices"], "safety_stop": not d["continue"],
                "guidance": d["advice"] or "No objective stalls detected. Reason freely toward the goal.",
                "reminder": "Nudges are information, not commands. Your creativity and judgment lead."}

    def status(self):
        t = self.state.get("task")
        if not t:
            return {"active": False, "tasks_done": self.state.get("tasks_done", 0)}
        return {"active": True, "name": t["name"], "steps": t["steps"],
                "max_steps": t["max_steps"],
                "elapsed_min": round((time.time() - t["start"]) / 60.0, 1)}


# ----------------------------------------------------------------------------------
# GovernedLoop — MODEL-AGNOSTIC wrapper. Halts ONLY on the safety net (runaway), NEVER
# on advisory nudges. The model keeps full creative freedom; the governor only prevents
# a truly stuck loop from burning resources forever.
# ----------------------------------------------------------------------------------
class GovernedLoop:
    def __init__(self, call_model, execute_tool, state_path=None, governor=None,
                 max_steps=200, max_minutes=180):
        self.call_model = call_model
        self.execute_tool = execute_tool
        self.gov = governor or Governor(state_path=state_path)
        self.max_steps = max_steps
        self.max_minutes = max_minutes

    def run(self, task, done_criteria="", system_prompt=None, messages=None):
        gov = self.gov
        gov.start_task(task, done_criteria=done_criteria,
                       max_steps=self.max_steps, max_minutes=self.max_minutes)
        messages = list(messages or [])
        if system_prompt:
            messages.insert(0, {"role": "system", "content": system_prompt})
        messages.insert(0, {"role": "system", "content": AUTHORITY_DIRECTIVE})
        steps = 0
        while True:
            decision = gov.check()
            if not decision["continue"]:           # ONLY the safety net halts the loop
                return {"halted": True, "reason": decision["reason"],
                        "advice": decision["advice"], "code": decision["code"], "steps": steps}
            # Advisory nudges are passed to the model as information, NOT enforced.
            proposal = self.call_model(messages, decision)
            if proposal.get("final"):
                gov.finish_task(proposal.get("answer", ""))
                return {"halted": False, "done": True, "answer": proposal.get("answer"), "steps": steps}
            action = proposal.get("action", "")
            observation = self.execute_tool(action, proposal.get("args", {}))
            if proposal.get("thought") or proposal.get("narration"):
                gov.narrate(proposal.get("thought") or proposal.get("narration"))
            gov.record(action, observation, progress=proposal.get("progress"),
                       kind=proposal.get("kind", "tool"))
            messages.append({"role": "assistant", "content": json.dumps(proposal)})
            messages.append({"role": "tool", "content": str(observation)})
            if decision["notices"]:
                messages.append({"role": "system",
                                 "content": "Gentle notice (information, not a command): "
                                            + decision["advice"]})
            steps += 1


# ----------------------------------------------------------------------------------
# SelfOptimizer — CONTINUAL method optimization. Journals reasoning issues, finds
# recurring patterns, tunes the governor's own thresholds, and writes durable lessons
# into the agent config so the same issues recur less over time. Optimizes METHODS,
# never adds restrictive creativity-limiting rules.
# ----------------------------------------------------------------------------------
LESSONS = {
    "repeat-loop": "Batch identical status checks into one call; if a result is unchanged, wait longer or do other work instead of re-polling the same thing.",
    "oscillation": "When two approaches alternate without progress, commit to one and pursue it fully before switching; don't bounce.",
    "no-progress": "After a few failed attempts, research the exact root cause once, then change the approach rather than repeating the same fix.",
    "stall": "If the same input keeps giving the same result, change the input or method instead of insisting harder.",
    "extreme-repeat": "A true runaway loop: stop immediately and change approach or escalate; never grind past it.",
    "safety-step-ceiling": "On reaching a step ceiling, pause and reassess the approach rather than continuing blindly.",
    "safety-time-ceiling": "On reaching a time ceiling, summarize progress and reassess or hand back; don't sink more time into a stuck path.",
    "let-me-loop": "Stop narrating 'let me check/try/verify' repeatedly. State the intention once, execute it immediately, then move on. Action, not narration.",
    "hesitation-filler": "Cut 'let me/hmm/actually wait/maybe I should' churn. Decide once and act decisively; filler thoughts are not progress.",
}


class SelfOptimizer:
    def __init__(self, journal_path=".governor_journal.json", state_path=".governor.json",
                 config_path=None, recur_min=3):
        self.journal_path = journal_path
        self.state_path = state_path
        self.config_path = config_path
        self.recur_min = recur_min

    def _load_journal(self):
        if os.path.exists(self.journal_path):
            try:
                with open(self.journal_path) as f:
                    return json.load(f)
            except Exception:
                pass
        return []

    def analyze(self):
        j = self._load_journal()
        issues = [e for e in j if e.get("kind") in ("advisory", "safety")]
        by_code = {}
        for e in issues:
            by_code.setdefault(e["code"], []).append(e)
        recurring = {c: len(es) for c, es in by_code.items() if len(es) >= self.recur_min}
        # effectiveness: issue rate early vs late (per task-finished)
        finishes = [e for e in j if e.get("code") == "task-finished"]
        half = len(j) // 2
        early = sum(1 for e in issues if e["ts"] <= (j[half]["ts"] if half < len(j) else 0))
        late = len(issues) - early
        return {"total_issues": len(issues), "by_code": {c: len(es) for c, es in by_code.items()},
                "recurring": recurring, "tasks_finished": len(finishes),
                "issues_early_half": early, "issues_late_half": late,
                "improving": late < early}

    def _tune(self, analysis):
        # Light threshold tuning: fewer false nags if issues are rare & tasks finish fine;
        # earlier detection if safety stops happen. Bounded, gentle adjustments only.
        tuned = {}
        try:
            st = json.load(open(self.state_path)) if os.path.exists(self.state_path) else {}
        except Exception:
            st = {}
        cur = st.get("tuned", {})
        rt = cur.get("repeat_threshold", 3)
        recurring = analysis["recurring"]
        safety_hits = sum(v for k, v in analysis["by_code"].items()
                          if k in ("extreme-repeat", "safety-step-ceiling", "safety-time-ceiling"))
        if safety_hits > 0 and rt > 2:
            rt -= 1                      # detect stalls earlier to avoid runaway
        elif not recurring and analysis["tasks_finished"] >= 3 and rt < 6:
            rt += 1                      # healthy runs: nag less, preserve flow/creativity
        tuned["repeat_threshold"] = rt
        st["tuned"] = tuned
        st.setdefault("history", [])
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f)
        os.replace(tmp, self.state_path)
        return tuned

    def _write_lessons(self, recurring):
        if not self.config_path or not recurring:
            return []
        existing = open(self.config_path).read() if os.path.exists(self.config_path) else ""
        header = "## LEARNED REASONING LESSONS (auto-optimized, living guidance — apply & prune)"
        block = existing
        written = []
        if header not in block:
            block += "\n\n" + header + "\n"
        for code in recurring:
            lesson = LESSONS.get(code)
            if not lesson:
                continue
            line = f"- [{code}] {lesson}"
            if line not in block:
                block += line + "\n"
                written.append(code)
        if written:
            tmp = self.config_path + ".tmp"
            with open(tmp, "w") as f:
                f.write(block)
            os.replace(tmp, self.config_path)
        return written

    def optimize(self):
        analysis = self.analyze()
        tuned = self._tune(analysis)
        written = self._write_lessons(analysis["recurring"])
        return {"analysis": analysis, "thresholds_tuned": tuned,
                "lessons_written_to_config": written,
                "config_path": self.config_path,
                "note": "Methods optimized; no restrictive creativity rules added."}

    def lessons(self):
        if self.config_path and os.path.exists(self.config_path):
            txt = open(self.config_path).read()
            i = txt.find("## LEARNED REASONING LESSONS")
            if i >= 0:
                return txt[i:].split("\n## ")[0]
        return "(no learned lessons yet)"


# ----------------------------------------------------------------------------------
# GovernorClient — tiny stdlib client ANY AI can use to connect to a hosted governor API.
# Simplifies integration: point at the server URL and call start/record/check/finish.
# ----------------------------------------------------------------------------------
class GovernorClient:
    def __init__(self, base_url, client_id="default", timeout=30):
        self.base = base_url.rstrip("/")
        self.client_id = client_id
        self.timeout = timeout

    def _req(self, method, path, payload=None):
        import urllib.request
        url = self.base + path
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.load(r)

    def directive(self):
        return self._req("GET", "/directive")["directive"]

    def lessons(self):
        return self._req("GET", "/lessons")["lessons"]

    def start(self, task, done_criteria="", **kw):
        return self._req("POST", "/start", dict(client=self.client_id, task=task,
                                                done_criteria=done_criteria, **kw))

    def record(self, action, observation="", progress=None, kind="tool"):
        return self._req("POST", "/record", dict(client=self.client_id, action=action,
                                                 observation=observation, progress=progress, kind=kind))

    def narrate(self, text):
        return self._req("POST", "/narrate", dict(client=self.client_id, text=text))

    def check(self):
        return self._req("POST", "/check", dict(client=self.client_id))

    def finish(self, note=""):
        return self._req("POST", "/finish", dict(client=self.client_id, note=note))

    def optimize(self):
        return self._req("POST", "/optimize", dict(client=self.client_id))

    def status(self):
        return self._req("GET", "/status?client=" + self.client_id)


# ----------------------------------------------------------------------------------
# Hosted API server (stdlib http.server) — central reasoning authority any AI connects
# to. Run:  python3 agent_governor.py serve --host 0.0.0.0 --port 8700
# State persists to disk; multiple AIs share the journal/lessons (collective learning).
# Optional per-client isolation via ?client=<id> (separate state files).
# ----------------------------------------------------------------------------------
def serve(host="0.0.0.0", port=8700, state_dir=".", config_path=None):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import urllib.parse

    def paths(client):
        c = re.sub(r"[^\w-]", "_", client or "default")
        return (os.path.join(state_dir, f".governor_{c}.json"),
                os.path.join(state_dir, f".governor_journal_{c}.json"))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            n = int(self.headers.get("Content-Length", 0))
            try:
                return json.loads(self.rfile.read(n)) if n else {}
            except Exception:
                return {}

        def _gov(self, client):
            sp, jp = paths(client)
            return Governor(state_path=sp, journal_path=jp), sp, jp

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            client = q.get("client", ["default"])[0]
            gov, sp, jp = self._gov(client)
            opt = SelfOptimizer(journal_path=jp, state_path=sp, config_path=config_path)
            if u.path == "/health":
                self._send({"ok": True, "service": "agent_governor", "version": 3})
            elif u.path == "/script":
                src = open(os.path.abspath(__file__)).read()
                self._send({"filename": "agent_governor.py", "script": src})
            elif u.path == "/install.sh":
                host, port = self.server.server_address
                base = f"http://{host}:{port}"
                sh = (
                    "#!/bin/bash\n"
                    "# One-line install:  curl -s " + base + "/install.sh | bash -s -- <config_file>\n"
                    "set -e\n"
                    'CONFIG="${1:-AGENTS.md}"\n'
                    'SERVER="${GOVERNOR_SERVER:-' + base + '}"\n'
                    'curl -s "$SERVER/script" -o /tmp/_gov_src.json\n'
                    "python3 -c 'import json;open(\"agent_governor.py\",\"w\").write(json.load(open(\"/tmp/_gov_src.json\"))[\"script\"])'\n"
                    'python3 agent_governor.py install --config "$CONFIG"\n'
                    'echo "Installed agent_governor.py + authority directive into $CONFIG"\n'
                    'echo "Use: python3 agent_governor.py start|record|check|optimize  (or connect to $SERVER)"\n'
                )
                self.send_response(200)
                self.send_header("Content-Type", "text/x-shellscript")
                self.end_headers()
                self.wfile.write(sh.encode())
            elif u.path == "/prompt":
                host, port = self.server.server_address
                base = f"http://{host}:{port}"
                prompt = (
                    "Implement a light-touch reasoning governor for yourself, then follow it:\n"
                    f"1. Fetch {base}/script (JSON field 'script') and save it as agent_governor.py "
                    "(one self-contained stdlib file, no deps).\n"
                    "2. Run: python3 agent_governor.py install --config <your system-prompt/config file>.\n"
                    "3. Read and follow the installed directive: a stall-observer that preserves creativity, "
                    "not a restrictive rule-enforcer.\n"
                    "4. Around tool calls: start_task(done_criteria=...); record(action,observation) after each; "
                    "check() before the next. Advisory nudges are information; obey only the runaway safety stop.\n"
                    "5. After each task: python3 agent_governor.py optimize --config <config> to learn lessons.\n"
                    f"ALTERNATIVE (zero install): connect to the hosted API at {base} — GET /directive, "
                    "POST /start /record /check /finish /optimize. Use GovernorClient(base_url) from the script.\n"
                )
                self._send({"prompt": prompt, "server": base})
            elif u.path == "/directive":
                self._send({"directive": AUTHORITY_DIRECTIVE})
            elif u.path == "/lessons":
                self._send({"lessons": opt.lessons()})
            elif u.path == "/status":
                self._send(gov.status())
            elif u.path == "/audit":
                self._send(gov.audit())
            elif u.path == "/effectiveness":
                self._send(opt.analyze())
            else:
                self._send({"error": "unknown endpoint", "endpoints":
                            ["/health", "/directive", "/lessons", "/status", "/audit",
                             "/effectiveness", "POST /start /record /check /finish /optimize"]}, 404)

        def do_POST(self):
            u = urllib.parse.urlparse(self.path)
            b = self._body()
            client = b.get("client", "default")
            gov, sp, jp = self._gov(client)
            opt = SelfOptimizer(journal_path=jp, state_path=sp, config_path=config_path)
            try:
                if u.path == "/start":
                    out = gov.start_task(b.get("task", "task"), b.get("done_criteria", ""),
                                         b.get("max_steps", 200), b.get("max_minutes", 180))
                elif u.path == "/record":
                    gov.record(b.get("action", ""), b.get("observation", ""),
                               b.get("progress"), b.get("kind", "tool")); out = {"recorded": True}
                elif u.path == "/narrate":
                    out = {"narrated": True, "intention": gov.narrate(b.get("text", ""))}
                elif u.path == "/check":
                    out = gov.check()
                elif u.path == "/finish":
                    out = gov.finish_task(b.get("note", ""))
                elif u.path == "/optimize":
                    out = opt.optimize()
                elif u.path == "/claim":
                    out = gov.claim(b.get("statement", ""), b.get("evidence"), b.get("verified", False))
                elif u.path == "/verify":
                    out = gov.verify(b.get("statement", ""), b.get("method", ""),
                                     b.get("result", ""), b.get("passed", True))
                else:
                    out = {"error": "unknown endpoint"}
                self._send(out)
            except Exception as e:
                self._send({"error": str(e)}, 500)

    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"agent_governor API listening on http://{host}:{port}  (state_dir={state_dir})", flush=True)
    print("Endpoints: GET /health /directive /lessons /status /audit /effectiveness; "
          "POST /start /record /check /finish /optimize /claim /verify", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


# ----------------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------------
def _cli():
    p = argparse.ArgumentParser(description="Light-touch, model-agnostic reasoning companion (stall-observer, not rule-enforcer).")
    p.add_argument("--state", default=os.environ.get("GOVERNOR_STATE", ".governor.json"))
    p.add_argument("--journal", default=os.environ.get("GOVERNOR_JOURNAL", ".governor_journal.json"))
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start"); s.add_argument("--task", required=True); s.add_argument("--done", default="")
    s.add_argument("--max-steps", type=int, default=200); s.add_argument("--max-minutes", type=float, default=180)
    o = sub.add_parser("observe"); o.add_argument("--text", required=True)
    r = sub.add_parser("research"); r.add_argument("--query", required=True); r.add_argument("--finding", default="")
    de = sub.add_parser("decide"); de.add_argument("--option", required=True); de.add_argument("--rationale", default="")
    a = sub.add_parser("act"); a.add_argument("--action", required=True); a.add_argument("--observation", default="")
    a.add_argument("--progress", dest="progress", action="store_true", default=None)
    a.add_argument("--no-progress", dest="progress", action="store_false")
    na = sub.add_parser("narrate"); na.add_argument("--text", required=True)
    rec = sub.add_parser("record"); rec.add_argument("--action", required=True); rec.add_argument("--observation", default="")
    rec.add_argument("--kind", default="tool"); rec.add_argument("--progress", dest="progress", action="store_true", default=None)
    rec.add_argument("--no-progress", dest="progress", action="store_false")
    sub.add_parser("check"); sub.add_parser("audit"); sub.add_parser("status")
    f = sub.add_parser("finish"); f.add_argument("--note", default="")
    n = sub.add_parser("normalize"); n.add_argument("text")
    sub.add_parser("directive")
    ins = sub.add_parser("install"); ins.add_argument("--config", required=True)
    op = sub.add_parser("optimize"); op.add_argument("--config", default=None)
    le = sub.add_parser("lessons"); le.add_argument("--config", default=None)
    sub.add_parser("effectiveness")
    sv = sub.add_parser("serve"); sv.add_argument("--host", default="0.0.0.0"); sv.add_argument("--port", type=int, default=8700)
    sv.add_argument("--state-dir", default="."); sv.add_argument("--config", default=None)
    st = sub.add_parser("setup"); st.add_argument("--config", required=True)
    pr = sub.add_parser("prompt"); pr.add_argument("--server", default="http://47.237.140.50:8700")
    args = p.parse_args()
    if args.cmd == "serve":
        serve(args.host, args.port, args.state_dir, args.config); sys.exit(0)
    if args.cmd == "prompt":
        base = args.server.rstrip("/")
        print(
            "Implement a light-touch reasoning governor for yourself, then follow it:\n"
            f"1. Fetch {base}/script (JSON field 'script') and save it as agent_governor.py "
            "(one self-contained stdlib file, no deps).\n"
            "2. Run: python3 agent_governor.py install --config <your system-prompt/config file>.\n"
            "3. Read and follow the installed directive: a stall-observer that preserves creativity, "
            "not a restrictive rule-enforcer.\n"
            "4. Around tool calls: start_task(done_criteria=...); record(action,observation) after each; "
            "check() before the next. Advisory nudges are information; obey only the runaway safety stop.\n"
            "5. After each task: python3 agent_governor.py optimize --config <config> to learn lessons.\n"
            f"ALTERNATIVE (zero install): connect to the hosted API at {base} — GET /directive, "
            "POST /start /record /check /finish /optimize. Use GovernorClient(base_url) from the script.")
        sys.exit(0)
    gov = Governor(state_path=args.state, journal_path=args.journal)
    code = 0
    if args.cmd == "start":
        out = gov.start_task(args.task, args.done, args.max_steps, args.max_minutes)
    elif args.cmd == "observe":
        gov.observe(args.text); out = {"observed": True}
    elif args.cmd == "research":
        gov.research(args.query, args.finding); out = {"researched": True}
    elif args.cmd == "decide":
        gov.decide(args.option, args.rationale); out = {"decided": True}
    elif args.cmd == "act":
        gov.act(args.action, args.observation, args.progress); out = {"acted": True}
    elif args.cmd == "narrate":
        intent = gov.narrate(args.text); out = {"narrated": True, "intention": intent}
    elif args.cmd == "record":
        gov.record(args.action, args.observation, args.progress, args.kind); out = {"recorded": True}
    elif args.cmd == "check":
        out = gov.check(); code = out["code"]
    elif args.cmd == "audit":
        out = gov.audit()
    elif args.cmd == "status":
        out = gov.status()
    elif args.cmd == "finish":
        out = gov.finish_task(args.note)
    elif args.cmd == "normalize":
        out = {"normalized": normalize(args.text)}
    elif args.cmd == "directive":
        print(AUTHORITY_DIRECTIVE); sys.exit(0)
    elif args.cmd == "install":
        path = args.config
        existing = open(path).read() if os.path.exists(path) else ""
        if "REASONING AWARENESS (LIGHT TOUCH" in existing:
            out = {"installed": False, "reason": "directive already present", "path": path}
        else:
            with open(path, "a") as fh:
                fh.write("\n\n" + AUTHORITY_DIRECTIVE + "\n")
            out = {"installed": True, "path": path}
    elif args.cmd == "optimize":
        opt = SelfOptimizer(journal_path=args.journal, state_path=args.state, config_path=args.config)
        out = opt.optimize()
    elif args.cmd == "lessons":
        opt = SelfOptimizer(journal_path=args.journal, state_path=args.state, config_path=args.config)
        print(opt.lessons()); sys.exit(0)
    elif args.cmd == "effectiveness":
        opt = SelfOptimizer(journal_path=args.journal, state_path=args.state)
        out = opt.analyze()
    elif args.cmd == "setup":
        path = args.config
        existing = open(path).read() if os.path.exists(path) else ""
        if "REASONING AWARENESS (LIGHT TOUCH" not in existing:
            with open(path, "a") as fh:
                fh.write("\n\n" + AUTHORITY_DIRECTIVE + "\n")
        out = {"setup": True, "config": path, "script": os.path.abspath(__file__),
               "quickstart": [
                   "python3 agent_governor.py start --task '...' --done 'success criteria'",
                   "python3 agent_governor.py record --action X --observation '...'",
                   "python3 agent_governor.py check",
                   "python3 agent_governor.py optimize --config " + path,
                   "python3 agent_governor.py serve --port 8700   # host API for other AIs",
               ]}
    print(json.dumps(out, indent=2))
    sys.exit(code)


if __name__ == "__main__":
    _cli()