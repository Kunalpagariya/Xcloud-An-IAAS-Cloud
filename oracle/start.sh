#!/bin/sh
set -eu
mkdir -m 700 -p "$XDG_RUNTIME_DIR"
# Only processes inside this offline container can reach the display.
Xtigervnc :1 -geometry 1440x900 -depth 24 -localhost yes -SecurityTypes None \
  -rfbport 5901 -nolisten tcp -AlwaysShared &
vnc=$!
trap 'kill "$vnc" 2>/dev/null || true' EXIT
trap "exit 0" TERM INT
for i in $(seq 1 100); do
    if xdpyinfo >/dev/null 2>&1; then break; fi
    sleep .1
done
xdpyinfo >/dev/null
dbus-run-session -- xfce4-session &
desktop=$!
while kill -0 "$vnc" && kill -0 "$desktop"; do sleep 1; done
