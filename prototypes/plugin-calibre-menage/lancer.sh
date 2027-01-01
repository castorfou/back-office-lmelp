#!/usr/bin/env bash
# PROTOTYPE (ticket #552). À lancer sur le PC, hors du devcontainer.
# Travaille sur une copie de la bibliothèque et des réglages de Calibre.
# Tout effacer : rm -rf ~/calibre-prototype-lmelp
set -euo pipefail
ICI=$(cd "$(dirname "$0")" && pwd)
RECO=$(cd "$ICI/../plugin-calibre" && pwd)  # « Mes recommandations »
SOURCE=${SOURCE:-"$HOME/Calibre Library"}
COPIE=${COPIE:-"$HOME/calibre-prototype-lmelp"}

# Où est Calibre ? PATH, dossiers habituels (ou CALIBRE_BIN=/dossier), puis Flatpak
FLATPAK=com.calibre_ebook.calibre
DOSSIER=""
for d in "${CALIBRE_BIN:-}" "$(dirname "$(command -v calibre-debug || echo /x/x)")" \
         /opt/calibre "$HOME/calibre" "$HOME/calibre-bin/calibre" "$HOME/opt/calibre" \
         "$HOME/.local/calibre" "$HOME/.local/bin" /usr/local/bin /snap/bin; do
  if [ -n "$d" ] && [ -x "$d/calibre-debug" ]; then DOSSIER=$d; break; fi
done
if [ -n "$DOSSIER" ]; then
  echo "Calibre : $DOSSIER"
  REGLAGES=${REGLAGES:-"$HOME/.config/calibre"}
  cal() { local c=$1; shift; "$DOSSIER/$c" "$@"; }
elif command -v flatpak >/dev/null && flatpak info "$FLATPAK" >/dev/null 2>&1; then
  echo "Calibre : Flatpak"
  REGLAGES=${REGLAGES:-"$HOME/.var/app/$FLATPAK/config/calibre"}
  cal() { local c=$1; shift
    flatpak run --filesystem="$COPIE" --filesystem="$ICI" --filesystem="$RECO" \
      --env=CALIBRE_CONFIG_DIRECTORY="$CALIBRE_CONFIG_DIRECTORY" --command="$c" "$FLATPAK" "$@"; }
else
  echo "Calibre introuvable. Traces trouvées sur ce PC :"
  type -a calibre 2>/dev/null || true
  ps -eo args | grep -i '[c]alibre' | grep -v lancer.sh | head -5 || true
  grep -il calibre /usr/share/applications/*.desktop /usr/local/share/applications/*.desktop \
    "$HOME"/.local/share/applications/*.desktop 2>/dev/null | xargs -r grep -H '^Exec=' || true
  echo "Relance avec : CALIBRE_BIN=/dossier/de/calibre $0"
  exit 1
fi
[ -f "$ICI/plugin/babelio.json" ] || echo "plugin/babelio.json manque : les liens Babelio iront à l'accueil"
[ -f "$RECO/plugin/scores.json" ] || { echo "$RECO/plugin/scores.json manque"; exit 1; }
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
cal calibre-customize -b "$RECO/plugin"
cal calibre-customize -b "$ICI/plugin"
cal calibre-debug -e "$RECO/preparer.py" -- "$COPIE/bibliotheque" "$RECO/plugin"
cal calibre-debug -e "$ICI/preparer.py" -- "$COPIE/bibliotheque"
[ -n "${SANS_LANCER:-}" ] && exit 0
cal calibre --with-library "$COPIE/bibliotheque"
