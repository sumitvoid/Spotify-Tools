#!/bin/sh
set -e

BASE_URL="${SPOTIFY_INSTALL_BASE_URL:-https://sumitvoid.github.io/Spotify-Tools}"
if [ -n "${SPOTIFY_INSTALL_DIR:-}" ]; then
    INSTALL_DIR="$SPOTIFY_INSTALL_DIR"
elif [ "$(basename "$(pwd)")" = "spotify-tools" ] || [ "$(basename "$(pwd)")" = "Spotify-Tools" ]; then
    INSTALL_DIR="$(pwd)"
else
    INSTALL_DIR="$(pwd)/spotify-tools"
fi
BIN_DIR="$HOME/.local/bin"

# Colors
GREEN='\033[38;2;30;215;96m'
RED='\033[38;2;255;75;75m'
YELLOW='\033[38;2;255;210;50m'
WHITE='\033[1;97m'
GRAY='\033[90m'
BOLD='\033[1m'
RESET='\033[0m'

# Detect local directory when invoked via file (not piped from curl)
LOCAL_DIR=""
if [ -n "$0" ] && [ -f "$0" ]; then
    CAND_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd || true)
    if [ -n "$CAND_DIR" ] && [ -f "$CAND_DIR/scripts/spotify.py" ] && [ -f "$CAND_DIR/requirements.txt" ]; then
        LOCAL_DIR="$CAND_DIR"
    fi
fi

clear_screen() {
    if [ -t 1 ]; then
        printf '\033[3J\033[2J\033[H'
    fi
}

print_banner() {
    clear_screen
    printf "\n"
    printf "  ${GREEN}${BOLD}███████╗██████╗  ██████╗ ████████╗██╗███████╗██╗   ██╗${RESET}\n"
    printf "  ${GREEN}${BOLD}██╔════╝██╔══██╗██╔═══██╗╚══██╔══╝██║██╔════╝╚██╗ ██╔╝${RESET}\n"
    printf "  ${GREEN}${BOLD}███████╗██████╔╝██║   ██║   ██║   ██║█████╗   ╚████╔╝ ${RESET}\n"
    printf "  ${GREEN}${BOLD}╚════██║██╔═══╝ ██║   ██║   ██║   ██║██╔══╝    ╚██╔╝  ${RESET}\n"
    printf "  ${GREEN}${BOLD}███████║██║     ╚██████╔╝   ██║   ██║██║        ██║   ${RESET}\n"
    printf "  ${GREEN}${BOLD}╚══════╝╚═╝      ╚═════╝    ╚═╝   ╚═╝╚═╝        ╚═╝   ${RESET}\n"
    printf "\n"
    printf "  ${WHITE}Spotify Multi-Tool Installer${RESET} ${GRAY}(/check, /link-gen, /remove, /clean, /dead)${RESET}\n\n"
}

run_step() {
    label="$1"
    shift
    log_file=$(mktemp /tmp/sp_install_XXXXXX.log)

    if [ -t 1 ]; then
        "$@" >"$log_file" 2>&1 &
        pid=$!
        i=0
        while kill -0 "$pid" 2>/dev/null; do
            case $((i % 10)) in
                0) sp='⠋' ;; 1) sp='⠙' ;; 2) sp='⠹' ;; 3) sp='⠸' ;; 4) sp='⠼' ;;
                5) sp='⠴' ;; 6) sp='⠦' ;; 7) sp='⠧' ;; 8) sp='⠇' ;; 9) sp='⠏' ;;
            esac
            printf "\r\033[K  ${GREEN}${BOLD}%s${RESET} %s..." "$sp" "$label"
            i=$((i + 1))
            sleep 0.1
        done
        set +e
        wait "$pid"
        rc=$?
        set -e
        if [ "$rc" -eq 0 ]; then
            printf "\r\033[K  ${GREEN}${BOLD}[✓]${RESET} %s\n" "$label"
            rm -f "$log_file"
        else
            printf "\r\033[K  ${RED}${BOLD}[✗]${RESET} %s\n\n" "$label"
            tail -n 20 "$log_file" || true
            rm -f "$log_file"
            exit "$rc"
        fi
    else
        printf "  [*] %s...\n" "$label"
        if "$@" >"$log_file" 2>&1; then
            printf "  [✓] %s\n" "$label"
            rm -f "$log_file"
        else
            rc=$?
            printf "  [✗] %s\n" "$label"
            tail -n 20 "$log_file" || true
            rm -f "$log_file"
            exit "$rc"
        fi
    fi
}

step_fetch_files() {
    mkdir -p "$INSTALL_DIR/scripts"
    scripts_list="core.py check.py link_gen.py remove.py clean.py dead.py spotify.py"
    if [ -n "$LOCAL_DIR" ]; then
        if [ "$LOCAL_DIR" != "$INSTALL_DIR" ]; then
            for f in $scripts_list; do
                cp "$LOCAL_DIR/scripts/$f" "$INSTALL_DIR/scripts/$f"
            done
            cp "$LOCAL_DIR/requirements.txt" "$INSTALL_DIR/requirements.txt"
            [ -f "$LOCAL_DIR/README.md" ] && cp "$LOCAL_DIR/README.md" "$INSTALL_DIR/README.md" || true
            [ -f "$LOCAL_DIR/Profile.jpg" ] && cp "$LOCAL_DIR/Profile.jpg" "$INSTALL_DIR/Profile.jpg" || true
        fi
    else
        for f in $scripts_list; do
            curl -fsSL "$BASE_URL/scripts/$f" -o "$INSTALL_DIR/scripts/$f"
        done
        curl -fsSL "$BASE_URL/requirements.txt" -o "$INSTALL_DIR/requirements.txt"
        curl -fsSL "$BASE_URL/README.md" -o "$INSTALL_DIR/README.md" 2>/dev/null || true
        curl -fsSL "$BASE_URL/Profile.jpg" -o "$INSTALL_DIR/Profile.jpg" 2>/dev/null || true
    fi
}

step_python_deps() {
    if ! command -v python3 >/dev/null 2>&1; then
        echo "python3 is required but was not found." >&2
        return 1
    fi
    python3 -m pip install --upgrade -r "$INSTALL_DIR/requirements.txt" --break-system-packages 2>/dev/null || \
    python3 -m pip install --upgrade -r "$INSTALL_DIR/requirements.txt" --user 2>/dev/null || \
    python3 -m pip install --upgrade -r "$INSTALL_DIR/requirements.txt"
}

step_wire_command() {
    mkdir -p "$BIN_DIR"

    cat > "$BIN_DIR/spotify" << EOF
#!/bin/sh
exec python3 "$INSTALL_DIR/scripts/spotify.py" "\$@"
EOF
    chmod +x "$BIN_DIR/spotify"

    for rc in "$HOME/.bashrc" "$HOME/.zshrc" "$HOME/.profile"; do
        if [ -f "$rc" ]; then
            if ! grep -q '\$HOME/.local/bin' "$rc" 2>/dev/null; then
                printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$rc"
            fi
        fi
    done

    # Clean up installer .sh files, requirements.txt, and assets/ after installation
    rm -rf "$INSTALL_DIR/install.sh" "$INSTALL_DIR/setup.sh" "$INSTALL_DIR/requirements.txt" "$INSTALL_DIR/assets"
    if [ -n "$LOCAL_DIR" ] && [ "$LOCAL_DIR" != "$INSTALL_DIR" ] && [ -z "${SPOTIFY_KEEP_SH:-}" ]; then
        rm -rf "$LOCAL_DIR/install.sh" "$LOCAL_DIR/setup.sh" "$LOCAL_DIR/requirements.txt" "$LOCAL_DIR/assets"
    fi
}

print_banner

run_step "Installing Spotify-Tools files" step_fetch_files
run_step "Installing Python packages (requests, beautifulsoup4)" step_python_deps
run_step "Configuring global 'spotify' command" step_wire_command

printf "\n"
printf "  ${GREEN}${BOLD}✔ Setup complete!${RESET}\n"
printf "  ${WHITE}Start using command:${RESET} ${GREEN}${BOLD}spotify${RESET}\n"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *)
        printf "  ${YELLOW}Note:${RESET} Run ${WHITE}export PATH=\"\$HOME/.local/bin:\$PATH\"${RESET} or open a new terminal.\n"
        ;;
esac
printf "\n"
