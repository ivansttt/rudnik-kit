# `just check` is the gate: pytest on every unit outside tests/real, or on those RUDNIK_ONLY (or FLEET_ONLY) names, each under
# tests/conftest.py's FLEET_UNIT_SECONDS (60); its workers are the gate's PYTEST_XDIST_AUTO_NUM_WORKERS, or half the cores
# the cgroup's CPU limit leaves (spec 351).
# A named tests/real unit is refused (spec 77): check names it, says `just real` runs it, and exits 1.
# `just real` runs tests/real with a real runtime and the network; `just fmt` formats Python files; `just rehearse` tries the
# README on fresh containers; `just plugins-md` assembles docs/plugins.md.
check:            # the gate: fast, always green before a branch may land
    #!/usr/bin/env bash
    set -euo pipefail -f
    units=(${RUDNIK_ONLY:-${FLEET_ONLY:-}})
    # Whether a unit's path, its node selector cut and its `.`, `..` and empty segments resolved, lies in tests/real.
    is_real() {
        local path=${1%%::*} part; local -a parts kept=()
        [[ $path == /* ]] || path=$PWD/$path
        IFS=/ read -ra parts <<< "$path"
        for part in "${parts[@]}"; do
            case $part in ''|.) ;; ..) [[ ${#kept[@]} -eq 0 ]] || unset 'kept[-1]' ;; *) kept+=("$part") ;; esac
        done
        path=/$(IFS=/; echo "${kept[*]}")
        [[ $path == "$PWD/tests/real" || $path == "$PWD/tests/real/"* ]]
    }
    run=(); real=()
    for unit in "${units[@]}"; do
        if is_real "$unit"; then real+=("$unit"); else run+=("$unit"); fi
    done
    xdist=(); if python3 -c 'import xdist' 2>/dev/null; then
        # Half the cores detect counts (spec 351): the affinity set (taskset narrows it, OMP_NUM_THREADS does not) capped by the
        # cgroup's cpu.max under RUDNIK_MACHINE_ROOT (default /), so each unit's loop and its children get a core.
        cores='import sys, pathlib; from rudnik import detect; print(max(1, detect.cores(pathlib.Path(sys.argv[1])) // 2))'
        workers=auto; [[ -n ${PYTEST_XDIST_AUTO_NUM_WORKERS:-} ]] || workers=$(python3 -c "$cores" "${RUDNIK_MACHINE_ROOT:-/}")
        xdist=(-n "$workers")
    fi
    if [[ ${#real[@]} -eq 0 ]]; then exec python3 -m pytest -x -q "${xdist[@]}" --ignore=tests/real "${run[@]}"; fi
    echo "FLEET_ONLY names no shard this tree can run: ${real[*]}"
    echo "check leaves tests/real out: \`just real\` runs it, with a real runtime and the network"
    if [[ ${#run[@]} -gt 0 ]]; then python3 -m pytest -x -q "${xdist[@]}" --ignore=tests/real "${run[@]}" || true; fi
    exit 1  # the refusal: the kit reads the line above only on exit 1

# The real path in real containers: a real podman or docker and the network, which a box without fails (spec 040). Its own bound,
# thirty minutes a test: a cold image build, the ten-minute landing and the two stall cases.
real:             # the demo lands in the default image, nothing of a call outlives it, set-up dependencies reach a check
    FLEET_UNIT_SECONDS=1800 python3 -m pytest -q tests/real

# The kit runs `just fmt <files>` on the files a branch changed after each build round and commits what it rewrote, so the gate and the
# review see formatted code and a formatting fault costs no round. Python files alone; no files, the whole tree.
fmt *files:
    #!/usr/bin/env bash
    set -euo pipefail
    py=$(printf '%s\n' {{files}} | grep -E '\.pyi?$' || true); [[ -n "{{files}}" ]] || py=.
    [[ -z $py ]] || { ruff check -q --fix-only $py && ruff format -q $py; }

dev:              # what ui-check starts before it clicks around
    just --list

# A recipe that does not exist is honest: a placeholder that always passed once reported "fuzz: pass" with nothing run.
# Write the real one when a spec asks for it: test-fuzz (a time-boxed fuzzer), test-sanitize (ASan/UBSan, miri),
# test-perf (`pytest tests/perf -q --benchmark-only --benchmark-compare-fail=mean:10%`), test-contract (schemathesis),
# test-migration (up, down, up on a fresh db), test-a11y (axe on every page shot.mjs knows).

# The README rehearsed on fresh Ubuntu, Fedora and Arch containers (spec 71): podman or docker, the network and model accounts of two
# families. Writes rudnik-rehearsal.md where it is called; never part of `check`.
[no-cd]
rehearse *args:
    @python3 "{{justfile_directory()}}/tools/rehearse.py" {{args}}

# docs/plugins.md as one page, assembled from its fragments in docs/plugins.md.d/ (spec 109); DIR names another folder.
[no-cd]
plugins-md *args:
    @python3 "{{justfile_directory()}}/tools/plugins_md.py" {{args}}
