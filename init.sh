#!/usr/bin/env bash
set -o pipefail

export HOME=/root
export SHELL=/bin/bash

LOG=/root/init.log
TMP=$(mktemp)
HAS_ERROR=0

finish() {
  {
    [ "$HAS_ERROR" -eq 0 ] && echo "STATUS: OK" || echo "STATUS: ERROR"
    cat "$TMP"
  } > "$LOG"

  cat > /etc/profile.d/99-init-status.sh <<EOF
if [ -t 1 ]; then
  head -n 1 "$LOG"
  rm -f /etc/profile.d/99-init-status.sh
fi
EOF

  rm -f "$TMP" "$0"
}

trap 'HAS_ERROR=1' ERR
trap finish EXIT

exec > "$TMP" 2>&1

curl -fsSL https://fnm.vercel.app/install | bash
source /root/.bashrc
fnm install --latest
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"
uv python install
npm install -g firecrawl-cli
if [ -n "$FIRECRAWL_API_KEY" ]; then
  firecrawl login --api-key "$FIRECRAWL_API_KEY"
else
  echo "FIRECRAWL_API_KEY is not set" >&2
  false
fi
curl -fsSL https://claude.ai/install.sh | bash
if [ -n "$CLAUDE_CODE_OAUTH_TOKEN" ]; then
  curl -fsSL https://raw.githubusercontent.com/1PercentSync/incus-script/main/claude/settings.json | node -e '
    const fs = require("fs");
    const cfg = JSON.parse(fs.readFileSync(0, "utf8"));
    cfg.env.CLAUDE_CODE_OAUTH_TOKEN = process.env.CLAUDE_CODE_OAUTH_TOKEN;
    fs.writeFileSync("/root/.claude/settings.json", JSON.stringify(cfg, null, 2) + "\n");
  '
else
  echo "CLAUDE_CODE_OAUTH_TOKEN is not set" >&2
  false
fi
curl -fsSL https://raw.githubusercontent.com/1PercentSync/incus-script/main/claude/CLAUDE.md -o /root/.claude/CLAUDE.md
curl -fsSL --create-dirs https://raw.githubusercontent.com/1PercentSync/incus-script/main/ccstatusline/settings.json -o /root/.config/ccstatusline/settings.json
if [ -n "$GH_AUTH_TOKEN" ]; then
  printf '%s\n' "$GH_AUTH_TOKEN" | gh auth login -h github.com -p https --with-token
  gh auth setup-git
else
  echo "GH_AUTH_TOKEN is not set" >&2
  false
fi
if [ -n "$GIT_USER_NAME" ]; then
  git config --global user.name "$GIT_USER_NAME"
else
  echo "GIT_USER_NAME is not set" >&2
  false
fi
if [ -n "$GIT_USER_EMAIL" ]; then
  git config --global user.email "$GIT_USER_EMAIL"
else
  echo "GIT_USER_EMAIL is not set" >&2
  false
fi
git config --global init.defaultBranch main
curl -fsSL https://pi.dev/install.sh | sh
curl -fsSL https://raw.githubusercontent.com/1PercentSync/incus-script/main/pi/settings.json -o /root/.pi/agent/settings.json
curl -fsSL https://raw.githubusercontent.com/1PercentSync/incus-script/main/pi/AGENTS.md -o /root/.pi/agent/AGENTS.md
curl -fsSL --create-dirs https://raw.githubusercontent.com/1PercentSync/incus-script/main/pi/extensions/mistral-metadata.ts -o /root/.pi/agent/extensions/mistral-metadata.ts
if [ -n "$MISTRAL_API_KEY" ]; then
  node -e '
    const fs = require("fs");
    fs.writeFileSync(
      "/root/.pi/agent/auth.json",
      JSON.stringify({ mistral: { type: "api_key", key: process.env.MISTRAL_API_KEY } }, null, 2) + "\n",
      { mode: 0o600 },
    );
  '
else
  echo "MISTRAL_API_KEY is not set" >&2
  false
fi
curl -fsSL https://antigravity.google/cli/install.sh | bash
curl -fsSL --create-dirs https://raw.githubusercontent.com/1PercentSync/incus-script/main/agy/settings.json -o /root/.gemini/antigravity-cli/settings.json
curl -fsSL https://raw.githubusercontent.com/1PercentSync/incus-script/main/agy/statusline.py -o /root/.gemini/antigravity-cli/statusline.py
curl -fsSL https://raw.githubusercontent.com/1PercentSync/incus-script/main/agy/AGENTS.md -o /root/.gemini/AGENTS.md
curl -fsSL --create-dirs https://raw.githubusercontent.com/1PercentSync/incus-script/main/agy/config.json -o /root/.gemini/config/config.json
curl -fsSL --create-dirs https://raw.githubusercontent.com/1PercentSync/incus-script/main/agy/agents/minimal.md -o /root/.gemini/config/agents/minimal.md
curl -fsSL https://raw.githubusercontent.com/1PercentSync/incus-script/main/agy/agents/minimal-with-mcp.md -o /root/.gemini/config/agents/minimal-with-mcp.md
curl -fsSL --create-dirs https://raw.githubusercontent.com/1PercentSync/incus-script/main/agy/skills/session-reader/SKILL.md -o /root/.gemini/config/skills/session-reader/SKILL.md
curl -fsSL --create-dirs https://raw.githubusercontent.com/1PercentSync/incus-script/main/agy/skills/session-reader/scripts/parse_session.py -o /root/.gemini/config/skills/session-reader/scripts/parse_session.py
echo 'export AGY_CLI_AUTO_COMPACT_OVERRIDE=100%' >> /root/.bashrc
echo "alias agy='agy --agent Minimal'" >> /root/.bashrc
cat > /etc/profile.d/99-remote-control.sh <<'EOF'
if [ -t 1 ]; then
  if /root/.local/bin/agy login --status >/dev/null 2>&1; then
    if /root/.local/bin/agy remote-control start --name "$(hostname -s)"; then
      echo "agy: remote-control registered"
      rm -f /etc/profile.d/99-remote-control.sh
    fi
  else
    echo "agy: not logged in (remote-control not registered)"
  fi
fi
EOF
