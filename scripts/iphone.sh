#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$ROOT/vision/macos/KitchenPassCam.app"
chmod +x "$APP/Contents/MacOS/launcher"
open -W "$APP" --args "$@"
