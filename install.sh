#!/bin/bash
# Public one-line install of the Agent Reasoning Governor (generic, any AI, no deps).
#   curl -s https://raw.githubusercontent.com/DaddyBigFish/agent-governor/main/install.sh | bash -s -- <config_file>
set -e
CONFIG="${1:-AGENTS.md}"
RAW="${GOVERNOR_RAW:-https://raw.githubusercontent.com/DaddyBigFish/agent-governor/main}"
curl -fsSL "$RAW/agent_governor.py" -o agent_governor.py
python3 agent_governor.py install --config "$CONFIG"
echo "Installed agent_governor.py + light-touch directive into $CONFIG"
echo "Quickstart: python3 agent_governor.py setup --config $CONFIG"
echo "Host API:   python3 agent_governor.py serve --port 8700"
