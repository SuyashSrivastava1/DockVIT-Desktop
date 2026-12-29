# Provisioning Script Audit & Fixes

Original professor scripts are preserved **unchanged** in `reference/professor_scripts/`.
Audited production scripts live in `scripts/`.

| # | Issue in Original Script | Fix in Audited `scripts/` & `ProvisioningService` |
|---|---|---|
| 1 | `GPU="none"` passed `--gpus all` | `GPU="none"` now passes an empty `GPU_ARGS=()` array (no `--gpus` flag). |
| 2 | Escaped-quote string `--gpus \"device=$GPU\"` | Replaced with safe Bash array `GPU_ARGS=(--gpus "device=${GPU}")`. |
| 3 | Printed success even when `docker run` failed | `set -euo pipefail` + explicit `if ! docker run ...; then exit 1; fi` + post-run `docker container inspect`. |
| 4 | Batch script could fail individual items and exit 0 | Tracks `failed_count` and exits non-zero if any entry failed; Python independently inspects Docker. |
| 5 | `mv "$TEMP_FILE" "$INPUT_FILE"` breaks input-file locking | Uses permanent separate lock file `/opt/dockvit/data/provisioning.lock` via `PermanentFileLock` + `flock`. |
| 6 | No input validation | `ProvisioningConfig` (Pydantic) + Bash regexes validate numeric ID (`1024..65535`), CPU, RAM/SHM (`^[1-9][0-9]*[gm]$`, `SHM <= RAM`), and GPU (`0` or `1`). |
| 7 | Regex `grep -E "^${name}$"` for existence | Uses exact `docker container inspect "$CONTAINER_NAME"` and Docker SDK `containers.get(name)`. |
| 8 | Shared `user1_volume:/data` | Preserved unchanged; `delete_container` always passes `v=False`. |
