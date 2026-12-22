#!/usr/bin/env bash
# Runs the commands the README documents against a stack that is already up, and checks what they print.
set -euo pipefail
run() { docker compose exec -T ratecard ratecard "$@"; }
out=$(mktemp)

run profile > "$out"
grep -q "COST_ZERO" "$out" && echo "ok  profile"

run show BR01 > "$out"
grep -q "Prime" "$out" && echo "ok  show"

# The monthly run: rebuild through an earlier month, then through December, and price January twice.
run build --through 2026-11 --out reports/nov > "$out"
grep -q "published" "$out" && echo "ok  build through November"
run build --through 2026-12 --out reports/dec > "$out"
grep -q "review threshold" "$out" && echo "ok  build through December with a review list"
run assign --month 2027-01 > "$out"
first=$(tail -1 "$out")
run assign --month 2027-01 > "$out"
[ "$first" = "$(tail -1 "$out")" ] && echo "ok  assign twice: $first"

docker compose exec -T ratecard sh -c 'grep -q "Next-month error by network" reports/dec/validation_report.md'
docker compose exec -T ratecard sh -c 'test -s reports/dec/rate_card.csv && test -s reports/dec/outliers.csv'
echo "ok  report files"
rm -f "$out"
