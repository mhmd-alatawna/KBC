#!/usr/bin/env bash
# Set up AppWorldDirectory: check the project's structure, then clone, install and unpack AppWorld.
#
# Run it in Linux or WSL2 Ubuntu (not PowerShell), from anywhere:
#     bash setup.sh
#
# Every step says what it does and asks before running. Steps that are already done say so and
# change nothing, so the script is safe to re-run.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"       # .../KBC/AppWorldDirectory
REPO="$HERE/appworld"                                       # AppWorld's clone (never committed)
VENV="${APPWORLD_VENV:-$HOME/.venvs/appworld}"              # kept in the Linux home: much faster than /mnt/c
CONSTRAINTS="$HERE/constraints.txt"
APPWORLD_URL="https://github.com/StonyBrookNLP/appworld.git"
APPWORLD_COMMIT="42b5bcf3cd334fee33f0c37c02070a9f5807add5"  # the commit this project was built and checked on

declare -a RESULTS=()
summary() { echo; echo "=== Summary ==="; printf '%s\n' "${RESULTS[@]}"; }
step() {   # step "title" "what it does" function
    local title="$1" what="$2" fn="$3" answer
    echo; echo "=== $title ==="; echo "$what"
    read -r -p "Run this step? [y/N] " answer
    if [[ ! "$answer" =~ ^[Yy] ]]; then RESULTS+=("skipped  $title"); return 0; fi
    if "$fn"; then RESULTS+=("done     $title"); return 0; fi
    RESULTS+=("FAILED   $title"); summary
    echo "Fix the problem above and run setup.sh again (finished steps are detected and skipped)."
    exit 1
}

# ----------------------------------------------------------------------------- steps
check_structure() {
    local bad=0 f d
    for f in README.md main.py constraints.txt .gitignore \
             TestSuitesGenerators/README.md TestSuitesGenerators/generator_interface.py \
             TestSuitesGenerators/zero_shot_generator.py TestSuitesGenerators/zero_shot_prompt.md \
             Evaluators/README.md Evaluators/evaluator_interface.py Evaluators/pass_rate_evaluator.py; do
        [ -f "$HERE/$f" ] || { echo "missing: $f"; bad=1; }
    done
    grep -qx "appworld/" "$HERE/.gitignore" \
        || { echo ".gitignore must contain the line 'appworld/': AppWorld's unpacked code must stay private"; bad=1; }
    [ -d "$REPO" ] || { mkdir -p "$REPO" && touch "$REPO/.gitkeep" && echo "created: appworld/"; }
    for d in TMP/Inputs TMP/GeneratedTests TMP/Results; do
        [ -f "$HERE/$d/.gitignore" ] && continue
        mkdir -p "$HERE/$d" && printf '*\n!.gitignore\n' > "$HERE/$d/.gitignore" && echo "created: $d/ (kept empty in git)"
    done
    [ $bad -eq 0 ] && echo "The project structure is complete."
    return $bad
}

check_tools() {
    local need=()
    git --version >/dev/null 2>&1 || need+=(git)
    git lfs version >/dev/null 2>&1 || need+=(git-lfs)
    python3 -c 'import ensurepip' >/dev/null 2>&1 || need+=(python3-venv)
    if [ ${#need[@]} -gt 0 ]; then
        echo "missing: ${need[*]}"
        command -v apt-get >/dev/null || { echo "Install them with your system's package manager."; return 1; }
        sudo apt-get update && sudo apt-get install -y "${need[@]}" || return 1
    fi
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
        echo "AppWorld needs Python 3.11+; this system has $(python3 --version 2>&1)."
        echo "On WSL, use Ubuntu 24.04 (wsl --install -d Ubuntu-24.04)."; return 1; }
    echo "git, git-lfs, $(python3 --version) and venv are available."
}

clone_appworld() {
    if [ -d "$REPO/.git" ]; then
        echo "Already cloned, at commit $(git -C "$REPO" rev-parse --short HEAD) (this project uses ${APPWORLD_COMMIT:0:7})."
        return 0
    fi
    # init + fetch instead of git clone, because the folder already exists (it holds .gitkeep)
    mkdir -p "$REPO" &&
    git config --global --add safe.directory "$REPO" &&
    git lfs install &&
    git -C "$REPO" init -q &&
    git -C "$REPO" config core.fileMode false &&          # /mnt/c has no real Linux permissions
    git -C "$REPO" remote add origin "$APPWORLD_URL" &&
    git -C "$REPO" fetch origin &&
    git -C "$REPO" checkout -q -B main "$APPWORLD_COMMIT" &&
    echo ".gitkeep" >> "$REPO/.git/info/exclude" &&
    echo "Cloned at commit ${APPWORLD_COMMIT:0:7}."
}

lfs_pull() {
    git -C "$REPO" lfs pull && ls -la "$REPO/src/appworld/.source" "$REPO/generate/.source"
}

install_env() {
    if [ -x "$VENV/bin/appworld" ]; then echo "Already installed in $VENV."; return 0; fi
    { [ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"; } &&
    "$VENV/bin/python" -m pip install --upgrade pip &&
    "$VENV/bin/python" -m pip install -e "$REPO" requests pytest -c "$CONSTRAINTS" || return 1
    "$VENV/bin/python" -m pip check || true   # informational
}

unpack_code() {
    if [ -d "$REPO/src/appworld/apps/venmo" ]; then echo "Already unpacked."; return 0; fi
    (cd "$REPO" && "$VENV/bin/appworld" install --repo)
}

download_data() {
    if [ -d "$REPO/data/tasks" ]; then echo "Already downloaded."; return 0; fi
    (cd "$REPO" && "$VENV/bin/appworld" download data)
}

smoke_test() {
    (cd "$REPO" && "$VENV/bin/python" - <<'PY'
from appworld import AppWorld, load_task_ids
task_id = load_task_ids("train")[0]
world = AppWorld(task_id=task_id, experiment_name="setup_check")
print("task", task_id, "->", world.task.instruction)
print(world.execute("print(apis.api_docs.show_app_descriptions())")[:500])
world.close()
PY
    )
}

verify_all() {
    echo "(one Todoist unit test is a known failure)"
    (cd "$REPO" && { "$VENV/bin/appworld" verify tests; "$VENV/bin/appworld" verify tasks; })
}

# ----------------------------------------------------------------------------- run
echo "AppWorldDirectory: $HERE"
echo "AppWorld clone:    $REPO (commit ${APPWORLD_COMMIT:0:7})"
echo "Python venv:       $VENV"
step "1/9 Check the project structure" \
     "Checks that the project's files are in place, and creates TMP's empty folders if they are missing." check_structure
step "2/9 Check the system tools" \
     "Checks for git, git-lfs and Python 3.11+ with venv, and offers to install missing ones with apt (asks for your password)." check_tools
step "3/9 Clone AppWorld" \
     "Clones $APPWORLD_URL into appworld/ at commit ${APPWORLD_COMMIT:0:7}." clone_appworld
step "4/9 Fetch AppWorld's encrypted bundles" \
     "Runs 'git lfs pull' in appworld/." lfs_pull
step "5/9 Install AppWorld" \
     "Creates the venv $VENV and installs AppWorld, requests and pytest with the pins in constraints.txt." install_env
step "6/9 Unpack AppWorld's code" \
     "Runs 'appworld install --repo': decrypts the apps, their unit tests and the task generators. Keep this code private." unpack_code
step "7/9 Download the benchmark data" \
     "Runs 'appworld download data' (about 174 MB) into appworld/data." download_data
step "8/9 Smoke test" \
     "Opens one task and calls one API." smoke_test
step "9/9 Verify everything" \
     "Runs AppWorld's unit tests and checks every task (takes a while)." verify_all
summary
echo
echo "Next: source $VENV/bin/activate && cd $HERE && python main.py --list"
