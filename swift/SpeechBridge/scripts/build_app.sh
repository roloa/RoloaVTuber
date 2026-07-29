#!/bin/zsh

set -euo pipefail

SCRIPT_DIRECTORY=${0:A:h}
PROJECT_DIRECTORY=${SCRIPT_DIRECTORY:h}
CONFIGURATION=${1:-debug}
APP_DIRECTORY="${PROJECT_DIRECTORY}/build/SpeechBridge.app"
CONTENTS_DIRECTORY="${APP_DIRECTORY}/Contents"
MACOS_DIRECTORY="${CONTENTS_DIRECTORY}/MacOS"

swift build \
  --package-path "${PROJECT_DIRECTORY}" \
  --configuration "${CONFIGURATION}"

BINARY_DIRECTORY=$(swift build \
  --package-path "${PROJECT_DIRECTORY}" \
  --configuration "${CONFIGURATION}" \
  --show-bin-path)

rm -rf "${APP_DIRECTORY}"
mkdir -p "${MACOS_DIRECTORY}"
cp "${BINARY_DIRECTORY}/SpeechBridge" "${MACOS_DIRECTORY}/SpeechBridge"
cp "${PROJECT_DIRECTORY}/Resources/Info.plist" "${CONTENTS_DIRECTORY}/Info.plist"

codesign \
  --force \
  --sign - \
  --entitlements "${PROJECT_DIRECTORY}/Resources/SpeechBridge.entitlements" \
  "${APP_DIRECTORY}"

echo "${APP_DIRECTORY}"
