#!/usr/bin/env bash
# Définition de « terminé » du projet.
# Sort en 0 si tout passe, non-zéro sinon. Affiche clairement ce qui échoue :
# le juge de /goal ne voit que cette sortie.
set -uo pipefail
cd "$(dirname "$0")/.."

FAIL=0
step() {
  local name="$1"; shift
  echo "▶ $name"
  if "$@"; then
    echo "  ✅ $name"
  else
    echo "  ❌ $name"
    FAIL=1
  fi
}

# Aucun fichier de données (suivi ou prêt à être ajouté) ne doit pouvoir être publié.
no_data_published() {
  local files found
  files="$(git ls-files --cached --others --exclude-standard)" || return 1
  found="$(printf '%s\n' "$files" | grep -E '^data/|\.(parquet|csv|jsonl|feather|pkl)$' | grep -vx 'data/README.md')"
  [ -z "$found" ] && return 0
  echo "  Fichiers de données publiables :"; printf '    %s\n' $found
  return 1
}

step "Environnement à jour" uv sync --locked --quiet
step "Lint"                 uv run --no-sync ruff check .
step "Format"               uv run --no-sync ruff format --check .
step "Tests"                uv run --no-sync pytest -q
step "Aucune donnée publiée" no_data_published
# TODO : test d'absence d'anticipation dès que l'alignement par date existe.

echo
if [ "$FAIL" -eq 0 ]; then
  echo "CHECK: PASS"
else
  echo "CHECK: FAIL"
fi
exit "$FAIL"
