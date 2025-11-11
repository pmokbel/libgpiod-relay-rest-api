#!/bin/bash
# Bump version script for GPIO Relay API
# Usage: ./bump_version.sh <new_version>
# Example: ./bump_version.sh 1.0.1

set -e

if [ -z "$1" ]; then
    echo "Usage: $0 <version>"
    echo "Example: $0 1.0.1"
    exit 1
fi

NEW_VERSION=$1

# Validate version format (basic semver check)
if ! [[ $NEW_VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "Error: Version must be in format X.Y.Z (e.g., 1.0.1)"
    exit 1
fi

# Get current version from server.py (macOS compatible)
CURRENT_VERSION=$(grep '__version__ = ' server.py | sed 's/__version__ = "\(.*\)"/\1/')

echo "Current version: $CURRENT_VERSION"
echo "New version: $NEW_VERSION"
echo

# Confirm
read -p "Update version from $CURRENT_VERSION to $NEW_VERSION? (y/n) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Cancelled."
    exit 0
fi

# Update version in server.py
sed -i.bak "s/__version__ = \".*\"/__version__ = \"$NEW_VERSION\"/" server.py
rm server.py.bak

echo "✓ Updated server.py"

# Commit the version change
git add server.py
git commit -m "Bump version to $NEW_VERSION"

echo "✓ Committed version change"

# Create git tag on the commit
git tag -a "v$NEW_VERSION" -m "Release $NEW_VERSION"

echo "✓ Created git tag v$NEW_VERSION"
echo
echo "Version bumped successfully!"
echo "To push changes and tag to remote:"
echo "  git push origin main"
echo "  git push origin v$NEW_VERSION"
