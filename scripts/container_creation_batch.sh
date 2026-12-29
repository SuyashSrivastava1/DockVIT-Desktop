#!/usr/bin/env bash
# Audited production batch container creation script for DockVIT.
# Preserves `EMP_ID CPU_CORES RAM SHM_SIZE GPU_ID` line format while fixing:
#   1. Uses permanent separate lock file (DOCKVIT_LOCK_FILE) via flock.
#      Respects DOCKVIT_LOCK_HELD=1 when invoked by Python ProvisioningService.
#   2. Uses exact `docker container inspect` instead of regex grep.
#   3. Tracks failed_count and returns non-zero if any entry failed.
#   4. Supports DOCKVIT_INPUT_FILE, DOCKVIT_LOG_FILE, DOCKVIT_CREATION_SCRIPT overrides.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INPUT_FILE="${DOCKVIT_INPUT_FILE:-containers_tobe_created.txt}"
LOG_FILE="${DOCKVIT_LOG_FILE:-container_creation.log}"
CREATION_SCRIPT="${DOCKVIT_CREATION_SCRIPT:-${SCRIPT_DIR}/container_creation.sh}"
LOCK_FILE="${DOCKVIT_LOCK_FILE:-/opt/dockvit/data/provisioning.lock}"

log_message() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

if [ "${DOCKVIT_LOCK_HELD:-0}" != "1" ]; then
    mkdir -p "$(dirname "$LOCK_FILE")"
    exec 9>"$LOCK_FILE"
    if ! flock -w 30 9; then
        log_message "ERROR: Could not acquire provisioning lock '$LOCK_FILE'."
        exit 1
    fi
fi

if [ ! -f "$INPUT_FILE" ]; then
    log_message "ERROR: Input file '$INPUT_FILE' not found."
    exit 1
fi

if [ ! -x "$CREATION_SCRIPT" ]; then
    log_message "ERROR: Creation script '$CREATION_SCRIPT' not found or not executable."
    exit 1
fi

TEMP_FILE=$(mktemp)
trap 'rm -f "$TEMP_FILE"' EXIT

failed_count=0
log_message "--- Starting batch container creation process ---"

while IFS= read -r line || [ -n "$line" ]; do
    line=$(echo "$line" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')

    if [ -z "$line" ] || [[ "$line" =~ ^# ]]; then
        continue
    fi

    read -r container_name cpus ram shm gpu extra <<< "$line"

    if [ -z "${container_name:-}" ] || [ -z "${cpus:-}" ] || [ -z "${ram:-}" ] || [ -z "${shm:-}" ] || [ -z "${gpu:-}" ] || [ -n "${extra:-}" ]; then
        log_message "WARNING: Invalid line format: '$line'. Keeping in '$INPUT_FILE'."
        echo "$line" >> "$TEMP_FILE"
        failed_count=$((failed_count + 1))
        continue
    fi

    if docker container inspect "$container_name" >/dev/null 2>&1; then
        log_message "SKIP: Container '$container_name' already exists. Keeping in '$INPUT_FILE'."
        echo "$line" >> "$TEMP_FILE"
        continue
    fi

    log_message "EXEC: Attempting creation for container '$container_name' with arguments: $line"

    if "$CREATION_SCRIPT" "$container_name" "$cpus" "$ram" "$shm" "$gpu" >> "$LOG_FILE" 2>&1; then
        log_message "SUCCESS: Container '$container_name' created successfully."
    else
        exit_status=$?
        log_message "FAILURE: Failed to create container '$container_name' (Exit code: $exit_status). Keeping in '$INPUT_FILE'."
        echo "$line" >> "$TEMP_FILE"
        failed_count=$((failed_count + 1))
    fi
done < "$INPUT_FILE"

mv "$TEMP_FILE" "$INPUT_FILE"
log_message "--- Batch container creation process finished (failed=$failed_count) ---"

if [ "$failed_count" -gt 0 ]; then
    exit 1
fi
exit 0
