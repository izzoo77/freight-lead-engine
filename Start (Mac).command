#!/bin/bash
# Double-click this file to start Freight Lead Engine.
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is needed (free). A download page will open."
  echo "Install it, then double-click this file again."
  open "https://www.python.org/downloads/"
  read -p "Press Enter to close..."
  exit 1
fi
python3 updater.py
python3 app.py
