#!/bin/sh
# Installs on a Mac what Wayseeker needs and what is missing. Works on Apple and Intel processors, macOS 13 or newer.
#
#     sh scripts/setup/install_mac.sh              (may be repeated at any time)
#     sh scripts/setup/install_mac.sh --dry-run    (only says what it would do)
#
# Python and its packages go into this folder (.tools and .venv), LaTeX goes into your Library folder (TinyTeX), a
# browser into Applications, and only when there is none. Nothing asks for a password. Git comes from Apple: its window opens
# at the end, and you may close it, because Wayseeker works without Git.
# shellcheck source=scripts/setup/unix_common.sh
. "$(dirname -- "$0")/unix_common.sh"
TEX_HOME="$HOME/Library/TinyTeX"
TEX_BY_HAND="By hand: https://tug.org/mactex/ (the full package), then run this script again."
GOOGLE_TEAM=EQHXZ8M8AV

read_options "$@"
if [ "$(uname -s)" != Darwin ] && [ "$DRY" = 0 ]; then
    say "This is not a Mac. For Linux: sh scripts/setup/install_linux.sh. For Windows: scripts/setup/install_windows.ps1"
    exit 2
fi
if [ "$(id -u)" = 0 ] && [ "$DRY" = 0 ]; then
    say "Please run this without sudo: everything belongs into your own folders."
    exit 2
fi

apple_tools() { xcode-select -p >/dev/null 2>&1; }

# /usr/bin holds stand-ins for python3 and git that open a window as long as Apple's tools are missing.
usable_program() {
    case "$1" in /usr/bin/*) apple_tools ;; esac
}

do_browser() {
    title "Browser"
    if ! pretend_missing browser; then
        for name in "Google Chrome" "Microsoft Edge" "Brave Browser" Arc Chromium Vivaldi Opera; do
            for place in /Applications "$HOME/Applications"; do
                if [ -d "$place/$name.app" ]; then
                    say "   there: $name"
                    return 0
                fi
            done
        done
    fi
    target=/Applications
    if [ ! -w "$target" ] || [ -d "$target/Google Chrome.app" ]; then
        target="$HOME/Applications"
    fi
    if [ "$DRY" = 1 ]; then
        say "   would install: Google Chrome into $target, about 300 MB"
        return 0
    fi
    say "   installing Google Chrome into $target"
    disk="$WORK/chrome"
    mkdir -p "$disk" "$target"
    if fetch https://dl.google.com/chrome/mac/universal/stable/GGRO/googlechrome.dmg "$WORK/chrome.dmg" &&
        quiet hdiutil attach -nobrowse -readonly -mountpoint "$disk" "$WORK/chrome.dmg"; then
        app="$disk/Google Chrome.app"
        if quiet codesign --verify --deep "$app" && codesign -dv "$app" 2>&1 | grep -q "^TeamIdentifier=$GOOGLE_TEAM\$" &&
            quiet ditto "$app" "$target/Google Chrome.app"; then
            say "   installed"
        else
            failed "Google Chrome. Install it by hand: https://www.google.com/chrome/"
        fi
        quiet hdiutil detach "$disk" -force
    else
        failed "Google Chrome. Install it by hand: https://www.google.com/chrome/"
    fi
}

do_git() {
    title "Git, only for easier updates"
    if ! pretend_missing git && git_program=$(command -v git) && usable_program "$git_program"; then
        say "   there: $(git --version)"
    elif [ "$DRY" = 1 ]; then
        say "   would open Apple's window for the developer tools, which bring Git"
    else
        quiet xcode-select --install
        say "   a window of Apple is open now"
        person "Git: click Install in the window of Apple (it downloads for some minutes in the background), or close the window. Wayseeker works without it."
    fi
}

processor=$(uname -m)
[ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ] && processor=arm64
say "This computer: macOS $(sw_vers -productVersion 2>/dev/null), $([ "$processor" = arm64 ] && echo "Apple processor" || echo "Intel processor")"
say "This folder: $ROOT"
begin
do_python
do_latex
do_browser
do_git
finish
