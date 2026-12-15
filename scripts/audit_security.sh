#!/usr/bin/env bash
# Run from any directory; use the project's activated virtualenv.
set -u
cd "$(dirname "$0")/.." || exit 1
mkdir -p audit-results
status=0
python -m pip check > audit-results/pip-check.txt 2>&1 || status=1
python -m pip freeze > audit-results/installed-versions.txt 2>&1 || status=1
python -m pip_audit -r requirements.txt --format json --output audit-results/dependencies.json > audit-results/pip-audit.log 2>&1 || status=1
python -m bandit -r src scripts -f json -o audit-results/bandit.json > audit-results/bandit.log 2>&1 || status=1
printf 'Audit exit status: %s (0 = all commands succeeded; inspect reports)\n' "$status"
exit "$status"
