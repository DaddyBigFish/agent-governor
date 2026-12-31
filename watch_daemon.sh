#!/bin/bash
# Autonomous self-tuning daemon: continuously analyzes the active session log, detects drift
# from the persisted baseline, and permanently retunes params to stay optimal. Self-correcting.
STATE=/opt/agent-governor/state
mkdir -p "$STATE"
while true; do
  LOG=$(ls -t /root/.pi/agent/sessions/*/*.jsonl 2>/dev/null | head -1)
  if [ -n "$LOG" ]; then
    python3 /opt/agent-governor/agent_governor.py tune-daemon --log "$LOG" \
      --interval 120 --drift-factor 1.25 >> "$STATE/tune.log" 2>&1
  fi
  sleep 30
done
