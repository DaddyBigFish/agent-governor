#!/usr/bin/env bash
# Agent Governor — generic one-line installer (Linux/macOS, Python 3.9+, no deps).
#   curl -fsSL https://raw.githubusercontent.com/DaddyBigFish/agent-governor/main/install.sh | bash
# Optional enforcement proxy:
#   curl -fsSL .../install.sh | bash -s -- --upstream https://YOUR_MODEL_API/v1 --key-env YOUR_API_KEY_ENV
set -e
RAW="${GOVERNOR_RAW:-https://raw.githubusercontent.com/DaddyBigFish/agent-governor/main}"
DEST="${GOVERNOR_HOME:-$HOME/.agent-governor}"
mkdir -p "$DEST"
echo "Downloading agent_governor.py -> $DEST"
curl -fsSL "$RAW/agent_governor.py" -o "$DEST/agent_governor.py"
python3 -c "import ast; ast.parse(open('$DEST/agent_governor.py').read())" && echo "Syntax OK"
echo
echo "Installed. Quick start:"
echo "  python3 $DEST/agent_governor.py engine-status"
echo "  python3 $DEST/agent_governor.py serve --port 8700          # API"
echo "  python3 $DEST/agent_governor.py optimize-all --log <logfile>"
if [ "$1" = "--upstream" ] && [ -n "$2" ]; then
  echo "Starting enforcement proxy -> $2"
  KEYENV="${4:-MODEL_API_KEY}"
  python3 "$DEST/agent_governor.py" install-all --upstream "$2" --port "${PORT:-8701}" --key-env "$KEYENV"
  echo "Point your agent's baseUrl at http://localhost:${PORT:-8701}"
else
  echo
  echo "To enforce on any agent, run:"
  echo "  python3 $DEST/agent_governor.py install-all --upstream https://YOUR_MODEL_API/v1 --key-env YOUR_API_KEY_ENV"
  echo "then set the agent's baseUrl to http://localhost:8701"
fi
