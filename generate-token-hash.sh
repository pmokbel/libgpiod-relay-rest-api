#!/bin/bash
# Generate SHA-256 hash for GPIO API token

set -e

echo "=== GPIO API Token Hash Generator ==="
echo

if [ -n "$1" ]; then
    # Token provided as argument
    TOKEN="$1"
else
    # Prompt for token
    echo "Enter your API token:"
    read -r TOKEN
    echo
fi

if [ -z "$TOKEN" ]; then
    echo "Error: Token cannot be empty"
    exit 1
fi

# Generate SHA-256 hash
HASH=$(echo -n "$TOKEN" | sha256sum | cut -d' ' -f1)

echo "Token: $TOKEN"
echo "SHA-256 Hash: $HASH"
echo
echo "Add this to your config.json:"
echo "  \"api_token_hash\": \"$HASH\""
