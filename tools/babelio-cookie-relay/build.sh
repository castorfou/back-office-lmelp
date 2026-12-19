#!/usr/bin/env bash
# Construit le .xpi du relai, et le fait signer par Mozilla (canal « unlisted »)
# quand AMO_JWT_ISSUER et AMO_JWT_SECRET sont définis.
set -euo pipefail
cd "$(dirname "$0")"

web_ext=(npx --yes web-ext@8)
options=(--source-dir . --artifacts-dir dist)
ignore=(--ignore-files build.sh README.md 'dist/**')

"${web_ext[@]}" lint --source-dir . "${ignore[@]}"
"${web_ext[@]}" build "${options[@]}" "${ignore[@]}" --overwrite-dest

if [[ -n "${AMO_JWT_ISSUER:-}" && -n "${AMO_JWT_SECRET:-}" ]]; then
  # Par l'environnement : les clés n'apparaissent pas dans la liste des processus
  WEB_EXT_API_KEY="$AMO_JWT_ISSUER" WEB_EXT_API_SECRET="$AMO_JWT_SECRET" \
    "${web_ext[@]}" sign "${options[@]}" "${ignore[@]}" --channel unlisted
else
  echo "AMO_JWT_ISSUER / AMO_JWT_SECRET absents : .xpi non signé dans dist/"
fi
