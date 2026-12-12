#!/usr/bin/env bash
set -o pipefail

export HOME=/root
export SHELL=/bin/bash

LOG=/root/init.log
TMP=$(mktemp)
HAS_ERROR=0
trap 'HAS_ERROR=1' ERR
trap '{ [ "$HAS_ERROR" -eq 0 ] && echo "STATUS: OK" || echo "STATUS: ERROR"; cat "$TMP"; } > "$LOG"; rm -f "$TMP"' EXIT

exec > "$TMP" 2>&1

curl -fsSL https://fnm.vercel.app/install | bash
source /root/.bashrc
