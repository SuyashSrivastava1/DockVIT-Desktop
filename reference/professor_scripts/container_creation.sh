#!/bin/bash

# MANDATORY ARGUMENT CHECK
CONTAINER_NAME=$1

if [ -z "$CONTAINER_NAME" ]; then
    echo "Error: Container name/port is required!"
    echo "Usage: $0 <container_name_or_port> [cpus] [ram] [shm_size] [gpu]"
    echo "Example: $0 5042 8 32g 8g 0"
    exit 1
fi

# Set port same as container name
PORT=$CONTAINER_NAME

# OPTIONAL ARGUMENTS WITH DEFAULTS
CPUS=${2:-4}         # Default: 4 CPUs
RAM=${3:-16g}        # Default: 16GB Memory
SHM=${4:-4g}         # Default: 4GB Shared Memory
GPU=${5:-all}        # Default: all GPUs (options: 0, 1, all, none)

# IMAGE NAME
IMAGE_NAME="custom-ubuntu-ssh"

# Format GPU flag based on input
if [ "$GPU" == "none" ]; then
    GPU_FLAG="--gpus all"
else
    GPU_FLAG="--gpus \"device=$GPU\""
    if [ "$GPU" == "all" ]; then
        GPU_FLAG="--gpus all"
    fi
fi

# METADATA LABEL
MONTH_YEAR=$(date +%b-%Y)       # e.g., Aug-2026

# RUN DOCKER CONTAINER
echo "=========================================="
echo " Creating Container: $CONTAINER_NAME (Port: $PORT)"
echo " CPUs: $CPUS | RAM: $RAM | SHM: $SHM | GPU: $GPU"
echo " Label (created_month_year): $MONTH_YEAR"
echo " Continuous Volume: user1_volume:/data"
echo "=========================================="

docker run -d \
  --name "$CONTAINER_NAME" \
  --restart unless-stopped \
  --cpus="$CPUS" \
  --memory="$RAM" \
  --shm-size="$SHM" \
  $GPU_FLAG \
  --label "created_month_year=$MONTH_YEAR" \
  -p "$PORT:22" \
  -v "user1_volume:/data" \
  "${IMAGE_NAME}"

echo "Container '$CONTAINER_NAME' successfully started on port $PORT."
