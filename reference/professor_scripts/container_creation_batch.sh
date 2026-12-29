#!/bin/bash

# Example: 53661 32 128g 2g 0
# Configuration files
INPUT_FILE="containers_tobe_created.txt"
LOG_FILE="container_creation.log"
CREATION_SCRIPT="./container_creation.sh"

# Helper function for logging with timestamp
log_message() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

# Verify input file exists
if [ ! -f "$INPUT_FILE" ]; then
    log_message "ERROR: Input file '$INPUT_FILE' not found."
    exit 1
fi

# Verify creation script exists and is executable
if [ ! -x "$CREATION_SCRIPT" ]; then
    log_message "ERROR: Creation script '$CREATION_SCRIPT' not found or not executable."
    exit 1
fi

# Temporary file to store remaining/failed container configs
TEMP_FILE=$(mktemp)

log_message "--- Starting batch container creation process ---"

# Read line by line from input file
while IFS= read -r line || [ -n "$line" ]; do
    # Trim leading/trailing whitespace
    line=$(echo "$line" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')

    # Skip empty lines or comment lines
    if [ -z "$line" ] || [[ "$line" =~ ^# ]]; then
        continue
    fi

    # Extract parameters (Container name is the first parameter)
    read -r container_name cpus ram shm gpu <<< "$line"

    # Check if container name was parsed
    if [ -z "$container_name" ]; then
        log_message "WARNING: Invalid or empty line encountered: '$line'. Skipping."
        continue
    fi

    # Check if a container with this name already exists in Docker
    if [ $(docker ps -a --format '{{.Names}}' | grep -E "^${container_name}$" | wc -l) -gt 0 ]; then
        log_message "SKIP: Container '$container_name' already exists. Keeping in '$INPUT_FILE'."
        echo "$line" >> "$TEMP_FILE"

        continue
    fi

    log_message "EXEC: Attempting creation for container '$container_name' with arguments: $line"

    # Execute the container creation script
    "$CREATION_SCRIPT" $line >> "$LOG_FILE" 2>&1
    exit_status=$?

    # Check execution status
    if [ $exit_status -eq 0 ]; then
        log_message "SUCCESS: Container '$container_name' created successfully."
        # Not writing to TEMP_FILE removes it from the input file
    else
        log_message "FAILURE: Failed to create container '$container_name' (Exit code: $exit_status). Keeping in '$INPUT_FILE'."
        echo "$line" >> "$TEMP_FILE"
    fi

done < "$INPUT_FILE"

# Atomically update input file with only remaining/failed entries
mv "$TEMP_FILE" "$INPUT_FILE"

log_message "--- Batch container creation process finished ---"
