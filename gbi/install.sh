#!/usr/bin/env bash
set -euo pipefail
npm install -g @anthropic-ai/claude-code@2.1.337 @openai/codex@0.174.0 --no-fund --no-audit
for cli in claude codex; do "$cli" --version; done

if [[ -x "$HOME/.local/bin/agy" ]]; then "$HOME/.local/bin/agy" --version; else echo "Install Antigravity CLI from https://antigravity.google/cli/ using the official installer."; exit 1; fi
