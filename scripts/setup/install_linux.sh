#!/bin/sh
# Installs on Linux what Wayseeker needs and what is missing: Debian, Ubuntu, Fedora, Arch, openSUSE, Alpine and their
# relatives, also inside Windows (WSL).
#
#     sh scripts/setup/install_linux.sh              (may be repeated at any time)
#     sh scripts/setup/install_linux.sh --dry-run    (only says what it would do)
#
# Python and its packages go into this folder (.tools and .venv), LaTeX goes into your home folder (TinyTeX). Git, a
# browser and small helpers come from your system and need the rights of an administrator: when they are available without a password,
# the script uses them, else it shows ONE line for you to paste into a terminal.
# shellcheck source=scripts/setup/unix_common.sh
. "$(dirname -- "$0")/unix_common.sh"
TEX_HOME="$HOME/.TinyTeX"
TEX_BY_HAND="Or take the LaTeX of your system, for example on Debian and Ubuntu: sudo apt-get install texlive-latex-extra texlive-fonts-recommended texlive-xetex lmodern. Then run this script again."

read_options "$@"
if [ "$(uname -s)" != Linux ] && [ "$DRY" = 0 ]; then
    say "This is not Linux. For a Mac: sh scripts/setup/install_mac.sh. For Windows: scripts/setup/install_windows.ps1"
    exit 2
fi

in_wsl() { uname -r | grep -qi microsoft; }

package_program=""
for candidate in apt-get dnf pacman zypper apk; do
    if command -v "$candidate" >/dev/null 2>&1; then
        package_program=$candidate
        break
    fi
done

if [ "$(id -u)" = 0 ]; then
    admin=""; may=1
elif [ "$DRY" = 0 ] && command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then
    admin="sudo"; may=1
else
    admin="sudo"; may=0
fi

install_line() {  # the command that installs these packages here
    case "$package_program" in
        apt-get) echo "apt-get install -y $*" ;;
        dnf)     echo "dnf install -y $*" ;;
        pacman)  echo "pacman -S --needed --noconfirm $*" ;;
        zypper)  echo "zypper --non-interactive install $*" ;;
        apk)     echo "apk add $*" ;;
    esac
}

updated=0
packages() {  # install packages of the system now; fails when that is not possible
    [ "$may" = 1 ] && [ -n "$package_program" ] || return 1
    if [ "$updated" = 0 ] && [ "$package_program" = apt-get ]; then
        quiet $admin apt-get update
        updated=1
    fi
    # shellcheck disable=SC2046,SC2086  # words on purpose
    quiet $admin env DEBIAN_FRONTEND=noninteractive $(install_line "$@")
}

do_helpers() {
    title "Git and small helpers"
    missing=""
    { command -v git >/dev/null 2>&1 && ! pretend_missing git; } || missing="$missing git"
    command -v perl >/dev/null 2>&1 || missing="$missing perl"
    if ! command -v xz >/dev/null 2>&1; then
        [ "$package_program" = apt-get ] && missing="$missing xz-utils" || missing="$missing xz"
    fi
    command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1 || missing="$missing curl"
    if [ -z "$missing" ]; then
        say "   there"
    elif [ "$DRY" = 1 ]; then
        say "   would install:$missing"
    # shellcheck disable=SC2086
    elif packages $missing; then
        say "   installed:$missing"
    else
        wanted="$wanted$missing"
        say "   missing:$missing (needs your password, see the end)"
    fi
}

do_browser() {
    title "Browser"
    if in_wsl; then
        say "   not here: Claude in Chrome does not work inside WSL"
        person "Forms on job pages: this Linux runs inside Windows, where Claude cannot use the browser. For that, set Wayseeker up on Windows itself instead."
        return 0
    fi
    if ! pretend_missing browser; then
        for name in google-chrome google-chrome-stable microsoft-edge microsoft-edge-stable chromium chromium-browser brave-browser vivaldi; do
            if command -v "$name" >/dev/null 2>&1; then
                say "   there: $name"
                return 0
            fi
        done
    fi
    case "$package_program:$(uname -m)" in
        apt-get:x86_64)              address=https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb ;;
        apt-get:aarch64)             address=https://dl.google.com/linux/direct/google-chrome-stable_current_arm64.deb ;;
        dnf:x86_64|zypper:x86_64)    address=https://dl.google.com/linux/direct/google-chrome-stable_current_x86_64.rpm ;;
        dnf:aarch64|zypper:aarch64)  address=https://dl.google.com/linux/direct/google-chrome-stable_current_aarch64.rpm ;;
        pacman:*|apk:*)              address=chromium ;;
        *)                           address="" ;;
    esac
    if [ -z "$address" ]; then
        person "A browser: install Google Chrome, Microsoft Edge or Chromium with the software program of your system."
        say "   missing (see the end)"
    elif [ "$DRY" = 1 ]; then
        say "   would install: $address"
    elif [ "$may" = 0 ]; then
        say "   missing (needs your password, see the end)"
        case "$address" in
            chromium) wanted="$wanted chromium" ;;
            *) person "A browser: open $address in any browser, open the file, and install it." ;;
        esac
    elif [ "$address" = chromium ]; then
        packages chromium && say "   installed: Chromium" || failed "a browser. Install Chrome or Chromium with the software program of your system."
    else
        file="$WORK/$(basename "$address")"
        # apt reads the file as another user, so the folder must be open to read
        chmod 755 "$WORK" 2>/dev/null
        if fetch "$address" "$file" && packages "$file"; then
            say "   installed: Google Chrome"
        else
            failed "Google Chrome. Install it by hand: https://www.google.com/chrome/"
        fi
    fi
}

wanted=""
name=$( (. /etc/os-release 2>/dev/null && printf '%s' "$PRETTY_NAME") 2>/dev/null)
say "This computer: ${name:-Linux}$(in_wsl && echo " inside Windows (WSL)"), $(uname -m)"
say "This folder: $ROOT"
begin
do_helpers
do_python
do_latex
do_browser
if [ -n "$wanted" ]; then
    # shellcheck disable=SC2086
    line=$(install_line $wanted)
    if [ -n "$line" ]; then
        person "Open a terminal window, paste this line and type the password of this computer: $admin $line
   Then run this script again."
    else
        person "Install these with the software program of your system, then run this script again:$wanted"
    fi
fi
finish
