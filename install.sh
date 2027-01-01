#!/usr/bin/env bash
# Agent Governor — generic one-line installer (Linux/macOS, Python 3.9+, no deps).
#   curl -fsSL https://raw.githubusercontent.com/DaddyBigFish/agent-governor/main/install.sh | bash
# Enforcement proxy + NEVER-BYPASS routing lock:
#   curl -fsSL .../install.sh | bash -s -- --upstream https://YOUR_MODEL_API/v1 --key-env YOUR_API_KEY_ENV \
#        --lock-config "/path/to/models-store.json" "/path/to/providers.json"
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
  UP="$2"; shift 2
  PORT="${PORT:-8701}"; KEYENV="MODEL_API_KEY"; LOCK=()
  while [ $# -gt 0 ]; do
    case "$1" in
      --key-env) KEYENV="$2"; shift 2;;
      --port) PORT="$2"; shift 2;;
      --lock-config) shift; while [ $# -gt 0 ] && [ "${1#--}" = "$1" ]; do LOCK+=("$1"); shift; done;;
      *) shift;;
    esac
  done
  echo "Starting enforcement proxy -> $UP"
  if [ ${#LOCK[@]} -gt 0 ]; then
    python3 "$DEST/agent_governor.py" install-all --upstream "$UP" --port "$PORT" --key-env "$KEYENV" --lock-config "${LOCK[@]}"
    echo "NEVER-BYPASS enabled: baseUrl locked to http://localhost:$PORT, drift auto-reverted. Remove only with --end."
  else
    python3 "$DEST/agent_governor.py" install-all --upstream "$UP" --port "$PORT" --key-env "$KEYENV"
    echo "Point your agent's baseUrl at http://localhost:$PORT (add --lock-config <paths> for never-bypass enforcement)"
  fi
else
  echo
  echo "To enforce on any agent (never-bypass), run:"
  echo "  python3 $DEST/agent_governor.py install-all --upstream https://YOUR_MODEL_API/v1 --key-env YOUR_API_KEY_ENV \\"
  echo "       --lock-config /path/to/models-store.json /path/to/providers.json"
  echo "then the enforcer keeps the agent's baseUrl locked to http://localhost:8701 (only --end removes it)"
fi
