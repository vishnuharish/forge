#!/usr/bin/env bash
# Run every check Forge has: lint, formatting, types, unused code and tests, backend and frontend.
# Every check runs even when an earlier one fails, so one run shows everything to fix.
# Exits non-zero if any check failed.
#
#   scripts/check.sh            # all checks
#   scripts/check.sh --fix      # rewrite formatting and safe lint fixes first, then check

set -uo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
failed=()

run() {
  local name="$1" dir="$2"
  shift 2
  printf '\n\033[1m== %s\033[0m\n' "$name"
  if (cd "$root/$dir" && "$@"); then
    printf '\033[32mok\033[0m  %s\n' "$name"
  else
    printf '\033[31mFAILED\033[0m  %s\n' "$name"
    failed+=("$name")
  fi
}

if [[ "${1:-}" == "--fix" ]]; then
  # Separate steps: a lint error ruff cannot fix must not stop the formatting.
  (cd "$root/backend" && uv run ruff check --fix --quiet)
  (cd "$root/backend" && uv run ruff format --quiet)
  (cd "$root/frontend" && npm run --silent fix >/dev/null)
  (cd "$root/backend/templates" && "$root/frontend/node_modules/.bin/biome" check --write >/dev/null)
fi

run "backend lint (ruff)" backend uv run ruff check
run "backend format (ruff)" backend uv run ruff format --check
run "backend types (mypy)" backend uv run mypy
run "backend unused code (vulture)" backend uv run vulture
run "backend tests and coverage (pytest)" backend uv run pytest -q --cov
# npm scripts, not npx: they use the project's own tools and never download a package
# (on npm, `tsc` and `biome` are unrelated packages). Run `npm install` in frontend/ first.
run "frontend lint and format (biome)" frontend npm run --silent check
run "app template lint and format (biome)" frontend npm run --silent check:template
run "frontend types (tsc)" frontend npm run --silent typecheck
run "frontend unused code (knip)" frontend npm run --silent unused
run "frontend tests (vitest)" frontend npm test --silent

echo
if ((${#failed[@]})); then
  printf '\033[31m%d check(s) failed:\033[0m\n' "${#failed[@]}"
  printf '  - %s\n' "${failed[@]}"
  exit 1
fi
printf '\033[32mAll checks passed.\033[0m\n'
