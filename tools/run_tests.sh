#!/usr/bin/env bash
# Every PC test, some at the same time; the output of those that fail. Exit status 1 when one failed.
cd "$(dirname "$0")/.." || exit 1
L=$(mktemp -d); export L
# The slowest files first, in parts that run at the same time (tools/test_part.py: together they are all of its tests)
SLOW="test_update.py:4 test_net.py:4 test_bundle.py:4 test_deploy.py:4"
{ echo test_built.py; for s in $SLOW; do for i in $(seq 0 $((${s#*:} - 1))); do echo "${s%:*} $i ${s#*:}"; done; done
  ls test_*.py | grep -vE "vm_pressure|^test_(built|update|net|bundle|deploy)\.py$"; } > "$L/todo"
xargs -P "${JOBS:-$(nproc)}" -I{} sh -c 'n=$(echo {} | tr " " _); case "{}" in *" "*) c="tools/test_part.py {}";; *) c={};; esac
  timeout 280 python3 $c > "$L/$n.log" 2>&1 || touch "$L/$n.failed"' < "$L/todo"
n=$(cut -d" " -f1 "$L/todo" | sort -u | wc -l); bad=$(ls "$L" | sed -n 's/\.failed$//p')
for f in $bad; do echo "=== $f"; tail -n 40 "$L/$f.log"; done
skip=$(cd "$L" && grep -o "skipped=[0-9]*" *.log | sed 's/\.log:skipped=/ /' | tr '\n' ',')      # (a tool is missing here: on GitHub nobody saw that for a while)
[ -z "$skip" ] || echo "tests skipped in: $skip"
echo "$n test files, failed: ${bad:-none}" | tr '\n' ' '; echo
[ "$(ls "$L"/*.log | wc -l)" = "$(wc -l < "$L/todo")" ] || { echo "some did not run"; exit 1; }
[ "$n" -ge 60 ] && [ -z "$bad" ]
