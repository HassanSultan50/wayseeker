# What install_mac.sh and install_linux.sh have in common. It is read by them and is not started by itself.
# shellcheck shell=sh

HERE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
ROOT=$(CDPATH='' cd -- "$HERE/../.." && pwd -P)
VENV="$ROOT/.venv"
PY="$VENV/bin/python"
TOOLS="$ROOT/.tools"
WORK="$ROOT/state/tmp/install"
LOG="$ROOT/state/tmp/install.log"
DRY=0
TODO=""
FAILED=""
# LaTeX packages of the two templates (names of TeX Live); what they need themselves comes with them.
TEX_PACKAGES="latex-bin pdftex lm microtype etoolbox iftex titlesec enumitem parskip xcolor hyperref geometry cmap babel-english hyphen-english xetex fontspec"

usage() {
    cat <<TEXT
Installs what Wayseeker needs and what is missing: Python with its packages, LaTeX, Git and a browser.
Everything comes from the official sources, and wherever possible into your own folders, without a password.

    sh $1              install; may be repeated at any time
    sh $1 --dry-run    only say what would be done
TEXT
}

read_options() {
    for option in "$@"; do
        case "$option" in
            --dry-run) DRY=1 ;;
            -h|--help) usage "scripts/setup/$(basename "$0")"; exit 0 ;;
            *) usage "scripts/setup/$(basename "$0")"; echo "Unknown option: $option"; exit 2 ;;
        esac
    done
}

say()   { printf '%s\n' "$*"; }
title() { printf '\n== %s\n' "$*"; }

# A step that only the person can do: collected and shown at the end.
person() {
    TODO="$TODO$1
"
}

# Something did not work. The script goes on, and the end says it again.
failed() {
    say "   NOT DONE: $1"
    FAILED="$FAILED$1
"
}

# Run a program quietly. Its output goes to the log; the last lines are shown when it fails.
quiet() {
    printf '\n$ %s\n' "$*" >>"$LOG"
    mark=$(wc -l <"$LOG")
    if "$@" >>"$LOG" 2>&1 </dev/null; then
        return 0
    fi
    tail -n +"$((mark + 1))" "$LOG" | tail -n 8 | sed 's/^/   | /'
    return 1
}

# For tests: WAYSEEKER_TEST_MISSING="python latex browser git" treats these programs as if they were not there.
pretend_missing() {
    case " $(printf '%s' "${WAYSEEKER_TEST_MISSING:-}" | tr ',' ' ') " in
        *" $1 "*) return 0 ;;
    esac
    return 1
}

fetch() {  # fetch <address> <file>
    say "   from $1"
    if command -v curl >/dev/null 2>&1; then
        quiet curl -fsSL --proto '=https' --retry 3 --retry-delay 3 --connect-timeout 30 -o "$2" "$1"
    elif command -v wget >/dev/null 2>&1; then
        quiet wget -q --tries=3 --timeout=60 -O "$2" "$1"
    else
        say "   there is neither curl nor wget on this computer"
        return 1
    fi
}

begin() {
    if [ "$DRY" = 1 ]; then
        say "This is a dry run: nothing is installed or changed."
        LOG=/dev/null
        return 0
    fi
    if ! mkdir -p "$WORK" 2>/dev/null || ! : >>"$LOG"; then
        say "Nothing can be written into $ROOT. Move the folder to a place of your own, for example your home folder."
        exit 1
    fi
    printf '\n===== %s: %s =====\n' "$(basename "$0")" "$(date)" >>"$LOG"
    say "Details stand in state/tmp/install.log"
}

# --- Python: a private one inside this folder; nothing else on the computer is touched ----------------------

python_works() {
    [ -x "$PY" ] || return 1
    WAYSEEKER_FOLDER="$ROOT" "$PY" -c '
import os, sys
import pymupdf
home, root = os.path.realpath(sys.base_prefix), os.path.realpath(os.environ["WAYSEEKER_FOLDER"])
moved = os.sep + ".tools" + os.sep in home and not home.startswith(root + os.sep)
sys.exit(1 if sys.version_info < (3, 10) or moved else 0)' >/dev/null 2>&1
}

uv_python() {
    UV="$TOOLS/uv/uv"
    if [ ! -x "$UV" ]; then
        fetch https://astral.sh/uv/install.sh "$WORK/uv-install.sh" || return 1
        quiet env UV_UNMANAGED_INSTALL="$TOOLS/uv" UV_NO_MODIFY_PATH=1 sh "$WORK/uv-install.sh" || return 1
    fi
    UV_PYTHON_INSTALL_DIR="$TOOLS/python"; UV_CACHE_DIR="$TOOLS/cache"; UV_NO_CONFIG=1; UV_NO_PROGRESS=1
    export UV_PYTHON_INSTALL_DIR UV_CACHE_DIR UV_NO_CONFIG UV_NO_PROGRESS
    say "   from https://github.com/astral-sh/python-build-standalone (Python 3.12)"
    quiet "$UV" python install 3.12 --no-bin &&
        quiet "$UV" venv --python 3.12 --managed-python --seed --clear --no-project "$VENV" &&
        quiet "$UV" pip install --python "$PY" --only-binary :all: --upgrade pymupdf
    result=$?
    rm -rf "$TOOLS/cache"
    return $result
}

# The way without uv: a Python of the computer that is new enough, in an environment of its own.
own_python() {
    for name in python3.13 python3.12 python3.11 python3.10 python3.14 python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
        program=$(command -v "$name" 2>/dev/null) || continue
        usable_program "$program" || continue
        "$program" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1 || continue
        say "   with $program, which is already on this computer"
        quiet "$program" -m venv --clear "$VENV" &&
            quiet "$PY" -m pip install --disable-pip-version-check --upgrade --only-binary=:all: pymupdf && return 0
    done
    return 1
}

# macOS keeps empty stand-ins in /usr/bin that open a window; install_mac.sh says which programs are real.
usable_program() { return 0; }

do_python() {
    title "Python"
    if python_works && ! pretend_missing python; then
        say "   there: $("$PY" -c 'import platform, pymupdf; print("Python", platform.python_version(), "with pymupdf", pymupdf.__version__)' 2>/dev/null)"
    elif [ "$DRY" = 1 ]; then
        say "   would install: Python 3.12 and pymupdf into this folder (.tools and .venv), about 150 MB"
    elif uv_python && python_works; then
        say "   installed into this folder"
    else
        say "   the first way did not work, trying the second"
        if own_python && python_works; then
            say "   installed into this folder"
        else
            failed "Python. Without it nothing works. Look at state/tmp/install.log; often the internet connection or a company network is the reason."
            return 1
        fi
    fi
}

# --- LaTeX: makes the PDFs -----------------------------------------------------------------------------------

latex_works() {
    ! pretend_missing latex && [ -x "$PY" ] && quiet "$PY" "$ROOT/scripts/doctor.py" --only latex
}

latex_programs() {  # the folder with the programs of TinyTeX
    for folder in "$TEX_HOME"/bin/*; do
        if [ -x "$folder/pdflatex" ]; then
            printf '%s' "$folder"
            return 0
        fi
    done
    return 1
}

add_tex_packages() {  # add_tex_packages <folder with tlmgr>
    # shellcheck disable=SC2086  # the list is meant to become several words
    quiet "$1/tlmgr" install $TEX_PACKAGES && return 0
    say "   once more, after an update of the package program"
    quiet "$1/tlmgr" update --self
    # shellcheck disable=SC2086
    quiet "$1/tlmgr" install $TEX_PACKAGES && return 0
    quiet "$1/tlmgr" install collection-latexrecommended collection-fontsrecommended enumitem titlesec
}

use_tinytex() {  # from now on this LaTeX is taken first; then both templates are tested with it
    bin=$(latex_programs) || return 1
    quiet "$PY" "$ROOT/scripts/setup/progress.py" latex "$bin" && quiet "$PY" "$ROOT/scripts/doctor.py" --only latex
}

do_latex() {
    title "LaTeX, the program that makes the PDFs"
    if [ "$DRY" = 1 ]; then
        found=$(command -v pdflatex 2>/dev/null)
        [ -n "$found" ] || found=$(latex_programs) || found=""
        if [ -n "$found" ] && ! pretend_missing latex; then
            say "   there: $found (the installation tests it with both templates)"
        else
            say "   would install: TinyTeX into $TEX_HOME, about 300 MB"
        fi
        return 0
    fi
    [ -x "$PY" ] || { failed "LaTeX, because Python is missing"; return 1; }
    if latex_works; then
        say "   there, and both templates work"
        return 0
    fi
    if bin=$(latex_programs) && ! pretend_missing latex; then
        say "   TinyTeX is there; adding the packages of the templates"
        add_tex_packages "$bin"
        if use_tinytex; then
            say "   works now"
            return 0
        fi
    fi
    case "$HOME" in
        *[!A-Za-z0-9/._-]*)
            failed "LaTeX. The name of your home folder has signs that TinyTeX does not like ($HOME). $TEX_BY_HAND"
            return 1 ;;
    esac
    if ! command -v perl >/dev/null 2>&1; then
        failed "LaTeX, because the program perl is missing (see the list below), then run this script again"
        return 1
    fi
    if [ -d "$TEX_HOME" ]; then   # the installer deletes an old one; it is kept beside instead
        quiet mv "$TEX_HOME" "$TEX_HOME-old-$(date +%Y%m%d%H%M%S)"
    fi
    say "   installing TinyTeX into $TEX_HOME (some minutes)"
    if fetch https://tinytex.yihui.org/install-bin-unix.sh "$WORK/tinytex.sh" && quiet sh "$WORK/tinytex.sh" "" --no-path && bin=$(latex_programs); then
        say "   adding the packages of the templates"
        add_tex_packages "$bin"
        if use_tinytex; then
            say "   installed, and both templates work"
            return 0
        fi
    fi
    failed "LaTeX. Look at state/tmp/install.log and run this script again when the internet connection is good. $TEX_BY_HAND"
    return 1
}

# --- the end ---------------------------------------------------------------------------------------------------

finish() {
    if [ "$DRY" = 1 ]; then
        title "At the end"
        say "   would switch the safety checks on, run the doctor and list what only you can do"
        show_person
        say ""
        say "RESULT: DRY RUN, nothing was changed"
        exit 0
    fi
    rm -rf "$WORK"
    title "Safety checks and doctor"
    ready=1
    if [ -x "$PY" ] && "$PY" "$ROOT/scripts/setup/enable_hooks.py"; then
        "$PY" "$ROOT/scripts/doctor.py" && ready=0
    fi
    if [ "$ready" = 0 ]; then
        "$PY" "$ROOT/scripts/setup/progress.py" done 1 >/dev/null
        "$PY" "$ROOT/scripts/setup/progress.py" done 2 >/dev/null
        person "In the Claude app: choose Code, then Local, then this folder, and trust it: $ROOT
   Then type: /setup"
    fi
    show_person
    if [ -n "$FAILED" ]; then
        title "Not done"
        printf '%s' "$FAILED" | sed 's/^/- /'
    fi
    say ""
    if [ "$ready" = 0 ]; then
        say "RESULT: OK. Python for Claude: $PY"
        exit 0
    fi
    say "RESULT: NOT FINISHED. Run this script again; it goes on where it stopped."
    exit 1
}

show_person() {
    [ -n "$TODO" ] || return 0
    title "What only you can do"
    printf '%s' "$TODO" | awk '/^   /{print; next} {n++; print n ". " $0}'
}
