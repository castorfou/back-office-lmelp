#!/usr/bin/env bash
# PROTOTYPE (ticket #550). À lancer sur le PC, hors du devcontainer.
# Travaille sur une copie de la bibliothèque et des réglages de Calibre.
# Tout effacer : rm -rf ~/calibre-prototype-lmelp
set -euo pipefail
ICI=$(cd "$(dirname "$0")" && pwd)
SOURCE=${SOURCE:-"$HOME/Calibre Library"}
REGLAGES=${REGLAGES:-"$HOME/.config/calibre"}
COPIE=${COPIE:-"$HOME/calibre-prototype-lmelp"}

command -v calibre-debug >/dev/null || { echo "calibre-debug introuvable"; exit 1; }
[ -f "$ICI/plugin/scores.json" ] || { echo "plugin/scores.json manque"; exit 1; }
if pgrep -x calibre >/dev/null; then echo "Ferme d'abord Calibre, puis relance."; exit 1; fi

if [ ! -f "$COPIE/bibliotheque/PROTOTYPE" ]; then
  echo "Copie de la bibliothèque (environ 3 Go) dans $COPIE ..."
  mkdir -p "$COPIE"
  cp -r --reflink=auto "$SOURCE" "$COPIE/bibliotheque"
  [ -d "$REGLAGES" ] && cp -r "$REGLAGES" "$COPIE/reglages"
  mkdir -p "$COPIE/reglages"
  touch "$COPIE/bibliotheque/PROTOTYPE"
fi
export CALIBRE_CONFIG_DIRECTORY="$COPIE/reglages"
calibre-customize -b "$ICI/plugin"
calibre-debug -e "$ICI/preparer.py" -- "$COPIE/bibliotheque" "$ICI/plugin"
[ -n "${SANS_LANCER:-}" ] && exit 0
exec calibre --with-library "$COPIE/bibliotheque"
