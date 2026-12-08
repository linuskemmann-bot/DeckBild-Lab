#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
test "$(id -u)" -ne 0
sha256sum -c SHA256SUMS
export DECKBILD_REQUIRE_AMD_GPU=1
unset DECKBILD_DOT4_INFER DECKBILD_MIXED_INFER DECKBILD_TILED_INFER
log="DeckBild-Quick-$(date -u +%Y%m%dT%H%M%SZ).log"
{
  cat COMMIT.txt
  for entry in "previous388 12 1 2" "w12_f2 12 1 2" "w32_f2 32 2 2" "w32_f4 32 2 4"; do
    read -r name width depth factor <<< "$entry"
    test "$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)" -ge 2162688
    printf 'model=%s\n' "$name"
    timeout --signal=TERM --kill-after=5s 45s ./factorial-bench . "$name.f32" "$width" "$depth" "$factor" hardware on unused
  done
  printf 'complete=1\n'
} 2>&1 | tee "$log"
printf 'Report: %s\n' "$log"
