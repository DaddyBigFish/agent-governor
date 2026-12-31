#!/bin/bash
# Autonomous reasoning-learning daemon: watches the active pi session log, detects
# reasoning pathologies (let-me loops, hesitation, repetition), self-fixes (lessons +
# threshold tuning), and tracks the learning curve. Persists + auto-restarts via systemd.
STATE=/opt/agent-governor/state
mkdir -p "$STATE"
while true; do
  LOG=$(ls -t /root/.pi/agent/sessions/*/*.jsonl 2>/dev/null | head -1)
  if [ -n "$LOG" ]; then
    python3 /opt/agent-governor/agent_governor.py --state "$STATE/watch.json" \
      --journal "$STATE/watch_journal.json" watch --log "$LOG" \
      --config "$STATE/lessons.md" --interval 60 >> "$STATE/watch.log" 2>&1
  fi
  sleep 30
done
