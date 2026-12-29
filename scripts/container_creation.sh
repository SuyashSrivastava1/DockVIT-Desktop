#!/usr/bin/env bash
# Audited production container creation script for DockVIT.
# Preserves professor's exact Docker contract while fixing:
#   1. GPU="none" now passes NO --gpus flag (previously passed --gpus all).
#   2. GPU flags use a safe Bash array instead of escaped-quote string expansion.
#   3. Explicit exit-code check on `docker run` before reporting success.
#   4. Strict input validation for container name/port, CPU, RAM, SHM, and GPU.
#   5. Exact `docker container inspect` check instead of regex matching.
#   6. Preserves `custom-ubuntu-ssh`, `user1_volume:/data`, `--restart unless-stopped`, `-p "$PORT:22"`.

set -euo pipefail

CONTAINER_NAME="${1:-}"
if [ -z "$CONTAINER_NAME" ]; then
    echo "Error: Container name/port is required!" >&2
    echo "Usage: $0 <container_name_or_port> [cpus] [ram] [shm_size] [gpu]" >&2
    echo "Example: $0 53661 32 128g 2g 0" >&2
    exit 1
fi

if ! [[ "$CONTAINER_NAME" =~ ^[0-9]+$ ]] || [ "$CONTAINER_NAME" -lt 1024 ] || [ "$CONTAINER_NAME" -gt 65535 ]; then
    echo "Error: Container name/port '$CONTAINER_NAME' must be numeric in range 1024..65535." >&2
    exit 2
fi

PORT="$CONTAINER_NAME"
CPUS="${2:-4}"
RAM="${3:-16g}"
SHM="${4:-4g}"
GPU="${5:-all}"
IMAGE_NAME="${DOCKVIT_DOCKER_IMAGE:-custom-ubuntu-ssh}"
SHARED_VOLUME="${DOCKVIT_SHARED_VOLUME:-user1_volume:/data}"

if ! [[ "$CPUS" =~ ^[1-9][0-9]*$ ]]; then
    echo "Error: CPUS '$CPUS' must be a positive integer." >&2
    exit 2
fi

if ! [[ "$RAM" =~ ^[1-9][0-9]*[gmGM]$ ]]; then
    echo "Error: RAM '$RAM' must match ^[1-9][0-9]*[gmGM]$ (e.g., 128g)." >&2
    exit 2
fi

if ! [[ "$SHM" =~ ^[1-9][0-9]*[gmGM]$ ]]; then
    echo "Error: SHM '$SHM' must match ^[1-9][0-9]*[gmGM]$ (e.g., 2g)." >&2
    exit 2
fi

declare -a GPU_ARGS=()
case "$GPU" in
    0|1)
        GPU_ARGS=(--gpus "device=${GPU}")
        ;;
    all)
        GPU_ARGS=(--gpus all)
        ;;
    none)
        GPU_ARGS=()
        ;;
    *)
        echo "Error: Invalid GPU '$GPU'. Allowed values: 0, 1, all, none." >&2
        exit 2
        ;;
esac

if docker container inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
    echo "Error: Container '$CONTAINER_NAME' already exists." >&2
    exit 3
fi

MONTH_YEAR=$(date +%b-%Y)

declare -a LABEL_ARGS=(
    --label "created_month_year=${MONTH_YEAR}"
    --label "dockvit.managed=true"
    --label "dockvit.gpu=${GPU}"
)
if [ -n "${DOCKVIT_REQUEST_ID:-}" ]; then
    LABEL_ARGS+=(--label "dockvit.request_id=${DOCKVIT_REQUEST_ID}")
fi

echo "=========================================="
echo " Creating Container: $CONTAINER_NAME (Port: $PORT)"
echo " CPUs: $CPUS | RAM: $RAM | SHM: $SHM | GPU: $GPU"
echo " Label (created_month_year): $MONTH_YEAR"
echo " Continuous Volume: $SHARED_VOLUME"
echo "=========================================="

if ! docker run -d \
    --name "$CONTAINER_NAME" \
    --restart unless-stopped \
    --cpus="$CPUS" \
    --memory="$RAM" \
    --shm-size="$SHM" \
    "${GPU_ARGS[@]}" \
    "${LABEL_ARGS[@]}" \
    -p "${PORT}:22" \
    -v "${SHARED_VOLUME}" \
    "${IMAGE_NAME}"; then
    echo "ERROR: docker run failed for container '$CONTAINER_NAME'." >&2
    exit 1
fi

if ! docker container inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
    echo "ERROR: Container '$CONTAINER_NAME' not found in Docker after docker run." >&2
    exit 1
fi

echo "Container '$CONTAINER_NAME' successfully started on port $PORT."
