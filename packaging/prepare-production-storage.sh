#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Bind mounts replace the image directories, so repair their ownership before
# the non-root backend starts writing uploads or runtime data. /data 的卷根
# 目录默认 root:root——python_script venv 引导锁要写在 /data 下（挂载点不可
# 改名，锁放父目录），漏 chown 会让冒烟报 [Errno 13] bootstrap.lock
# Permission denied（2026-12-09 r20 现场实证）。
exec "$ROOT/packaging/compose-ubuntu.sh" run --rm --no-deps \
  --user 0:0 \
  --entrypoint /bin/sh \
  backend \
  -c 'set -eu; mkdir -p /app/app/uploads /app/data /data; chown -R 1000:1000 /app/app/uploads /app/data /data'
