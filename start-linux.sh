#!/bin/bash
# Start Freight Lead Engine on Linux.
# Double-click it (choose "Run" / "Run as a Program" if asked), or in a terminal:
#   ./start-linux.sh
cd "$(dirname "$(readlink -f "$0")")" || exit 1

# Opened by double-click with no terminal? Reopen inside one, so there is a
# window to watch and to close when you're done (closing it stops the app).
if [ ! -t 1 ] && [ -z "$FLE_IN_TERMINAL" ]; then
  export FLE_IN_TERMINAL=1
  me="$PWD/$(basename "$0")"
  for t in x-terminal-emulator gnome-terminal konsole xfce4-terminal mate-terminal lxterminal tilix kitty alacritty xterm; do
    if command -v "$t" >/dev/null 2>&1; then
      case "$t" in
        gnome-terminal|tilix) exec "$t" -- bash "$me" ;;
        *)                    exec "$t" -e bash "$me" ;;
      esac
    fi
  done
  # No terminal program found: just carry on without a window.
fi

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1 && python -c 'import sys; sys.exit(sys.version_info[0] < 3)'; then
  PY=python
else
  echo "Python 3 is needed (free). Install it with your package manager, e.g.:"
  echo "  Ubuntu/Debian/Mint:  sudo apt install python3"
  echo "  Fedora:              sudo dnf install python3"
  echo "  Arch/Manjaro:        sudo pacman -S python"
  echo "Then start this file again."
  read -rp "Press Enter to close..."
  exit 1
fi

"$PY" updater.py
"$PY" app.py
echo
read -rp "Freight Lead Engine has stopped. Press Enter to close..."
