#!/usr/bin/env bash
# Every PC test, some at the same time; the output of those that fail. Exit status 1 when one failed.
cd "$(dirname "$0")/.." || exit 1
L=$(mktemp -d); export L
ls test_*.py | grep -v vm_pressure | xargs -P "${JOBS:-$(nproc)}" -I{} sh -c 'timeout 280 python3 {} > "$L/{}.log" 2>&1 || touch "$L/{}.failed"'
n=$(ls "$L"/*.log | wc -l); bad=$(ls "$L" | sed -n 's/\.failed$//p')
for f in $bad; do echo "=== $f"; tail -n 40 "$L/$f.log"; done
echo "$n test files, failed: ${bad:-none}" | tr '\n' ' '; echo
[ "$n" -ge 60 ] && [ -z "$bad" ]
