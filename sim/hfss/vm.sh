#!/bin/sh
# Run a Python script from this repo inside the Windows VM, with the PyAEDT environment, as the
# logged-in Windows user (AEDT only accepts script connections from the same user).
#
#   sim/hfss/vm.sh sim/hfss/aedt_status.py [args...]
#
# The repo is reached from Windows through the Parallels shared folder (\\Mac\Home = $HOME).
# Set VM to the Parallels VM name if it isn't "Windows 11".
set -e
VM=${VM:-"Windows 11"}
PY='%USERPROFILE%\pyaedt_env\Scripts\python.exe'
[ $# -ge 1 ] || { echo "usage: $0 script.py [args...]" >&2; exit 2; }
script=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
shift
case "$script" in
  "$HOME"/*) ;;
  *) echo "script must be under $HOME so the VM can see it" >&2; exit 2 ;;
esac
win='\\Mac\Home'$(printf '%s' "${script#$HOME}" | tr '/' '\\')
args=""
for a in "$@"; do args="$args \"$a\""; done
exec prlctl exec "$VM" --current-user cmd /c "\"$PY\" -u \"$win\"$args"
