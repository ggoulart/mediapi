#!/bin/sh
# Adjusts the volume and shows the bar on top of fullscreen video (wob)
S=@DEFAULT_AUDIO_SINK@
case "$1" in
  up)   wpctl set-mute $S 0; wpctl set-volume -l 1.0 $S 5%+ ;;
  down) wpctl set-volume $S 5%- ;;
  mute) wpctl set-mute $S toggle ;;
esac
v=$(wpctl get-volume $S)
case "$v" in *MUTED*) p=0 ;; *) p=$(echo "$v" | awk "{printf \"%d\", \$2*100}") ;; esac
F="$XDG_RUNTIME_DIR/wob.sock"; [ -p "$F" ] && echo "$p" > "$F"
