#!/bin/bash
# Make3D KlipperScreen: install on a printer, or bring an existing install up to date.
#
# Run on the printer as the normal user (biqu, pi, ...), NOT with sudo:
#     bash <(curl -fsSL https://raw.githubusercontent.com/Make3D-in/KlipperScreen/make3d/scripts/make3d-install.sh)
# or, after copying the KlipperScreen folder to the printer:
#     bash ~/KlipperScreen/scripts/make3d-install.sh
#
# What it does
#   1. puts the Make3D KlipperScreen (a git clone of REPO/BRANCH) at ~/KlipperScreen,
#      moving any other KlipperScreen there to ~/KlipperScreen.bak-<date> first
#   2. installs KlipperScreen's Python packages (plus qrcode for "Connect app")
#   3. points Moonraker's update manager at REPO, so Mainsail/Fluidd offer our updates
#   4. restarts Moonraker and KlipperScreen
# Running it again is safe: it only updates what is already there.

set -e

# ---- the Make3D repository and branch printers install and update from -------
REPO="${MAKE3D_REPO:-https://github.com/Make3D-in/KlipperScreen.git}"
BRANCH="${MAKE3D_BRANCH:-make3d}"
# -------------------------------------------------------------------------------

KS_DIR="${HOME}/KlipperScreen"
KS_ENV="${KLIPPERSCREEN_VENV:-${HOME}/.KlipperScreen-env}"
MOONRAKER_CONF="${MOONRAKER_CONF:-${HOME}/printer_data/config/moonraker.conf}"
STAMP="$(date +%Y%m%d-%H%M%S)"

say()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m!!  %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31mXX  %s\033[0m\n' "$*"; exit 1; }

[ "$(id -u)" -eq 0 ] && die "Run this as your normal user (e.g. biqu), not with sudo."
case "$REPO" in *YOUR_GITHUB*) die "Set REPO at the top of this script to your GitHub repository first." ;; esac
command -v git >/dev/null || { say "Installing git"; sudo apt-get update -qq && sudo apt-get install -y -qq git; }

# ---- 1. the code ----------------------------------------------------------------
sudo systemctl stop KlipperScreen 2>/dev/null || true

same_repo=false
if [ -d "${KS_DIR}/.git" ]; then
    current="$(git -C "$KS_DIR" remote get-url origin 2>/dev/null || true)"
    [ "${current%.git}" = "${REPO%.git}" ] && same_repo=true
fi

if $same_repo; then
    say "Updating the Make3D KlipperScreen in ${KS_DIR}"
    if [ -n "$(git -C "$KS_DIR" status --porcelain --untracked-files=no)" ]; then
        warn "Local file changes found in ${KS_DIR}; saving them to ${KS_DIR}.bak-${STAMP} and resetting."
        sudo cp -a "$KS_DIR" "${KS_DIR}.bak-${STAMP}"
    fi
    git -C "$KS_DIR" fetch --quiet origin "$BRANCH"
    git -C "$KS_DIR" checkout --quiet "$BRANCH" 2>/dev/null || git -C "$KS_DIR" checkout --quiet -b "$BRANCH" "origin/$BRANCH"
    git -C "$KS_DIR" reset --quiet --hard "origin/$BRANCH"
else
    if [ -e "$KS_DIR" ]; then
        say "Moving the existing KlipperScreen to ${KS_DIR}.bak-${STAMP}"
        sudo mv "$KS_DIR" "${KS_DIR}.bak-${STAMP}"
    fi
    say "Downloading the Make3D KlipperScreen (${BRANCH})"
    git clone --quiet --branch "$BRANCH" "$REPO" "$KS_DIR"
fi
sudo chown -R "$(id -un):$(id -gn)" "$KS_DIR"
chmod +x "$KS_DIR"/scripts/*.sh

# ---- 2. python packages (or a full first-time install) ----------------------------
SERVICE_FILE="${KS_SERVICE_FILE:-/etc/systemd/system/KlipperScreen.service}"
if [ -x "${KS_ENV}/bin/pip" ] && [ -f "$SERVICE_FILE" ]; then
    say "Installing Python packages"
    "${KS_ENV}/bin/pip" install --quiet --upgrade pip || true
    "${KS_ENV}/bin/pip" install --quiet -r "${KS_DIR}/scripts/KlipperScreen-requirements.txt"
else
    say "No KlipperScreen installed yet: running the full KlipperScreen installer (answer its questions)"
    "${KS_DIR}/scripts/KlipperScreen-install.sh"
fi

# ---- 3. Moonraker update manager -> our repository --------------------------------
if [ -f "$MOONRAKER_CONF" ]; then
    say "Pointing Moonraker's update manager at ${REPO}"
    cp "$MOONRAKER_CONF" "${MOONRAKER_CONF}.bak-${STAMP}"
    tmp="$(mktemp)"
    # drop any old [update_manager KlipperScreen] section (up to the next [section])
    awk 'BEGIN{skip=0}
         /^[[:space:]]*\[/ { skip = ($0 ~ /^[[:space:]]*\[update_manager[[:space:]]+KlipperScreen\]/) }
         !skip' "$MOONRAKER_CONF" > "$tmp"
    sed -i -e :a -e '/^\n*$/{$d;N;ba' -e '}' "$tmp"   # trim trailing blank lines
    cat >> "$tmp" <<EOF

[update_manager KlipperScreen]
type: git_repo
path: ${KS_DIR}
origin: ${REPO}
primary_branch: ${BRANCH}
virtualenv: ${KS_ENV}
requirements: scripts/KlipperScreen-requirements.txt
system_dependencies: scripts/system-dependencies.json
managed_services: KlipperScreen
EOF
    cat "$tmp" > "$MOONRAKER_CONF"
    rm -f "$tmp"
    sudo systemctl restart moonraker 2>/dev/null || warn "Could not restart Moonraker; restart it yourself."
else
    warn "${MOONRAKER_CONF} not found: add the [update_manager KlipperScreen] block by hand (see MAKE3D.md)."
fi

# ---- 4. start ----------------------------------------------------------------------
say "Starting KlipperScreen"
sudo systemctl restart KlipperScreen
sleep 3
if systemctl is-active --quiet KlipperScreen; then
    say "Done. KlipperScreen is running: $(git -C "$KS_DIR" describe --tags --always 2>/dev/null)"
else
    warn "KlipperScreen did not start. Last log lines:"
    journalctl -u KlipperScreen -n 30 --no-pager || true
    exit 1
fi
