#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Bind mounts replace the image directories, so repair their ownership before
# the non-root backend starts writing uploads or runtime data. 注意：/data
# （python-script-venv 卷的挂载父目录）是各容器内部的 root 属主目录，
# 这里 chown 不到它——该问题由 python_script_runtime 把引导锁放卷内根治，
# 运行中的容器临时解锁用 compose exec -u 0:0 chown。
exec "$ROOT/packaging/compose-ubuntu.sh" run --rm --no-deps \
  --user 0:0 \
  --entrypoint /bin/sh \
  backend \
  -c 'set -eu; mkdir -p /app/app/uploads /app/data; chown -R 1000:1000 /app/app/uploads /app/data'
