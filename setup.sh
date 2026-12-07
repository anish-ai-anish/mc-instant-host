#!/usr/bin/env bash
set -euo pipefail

# mc-instant-host setup for Android/Termux and Linux.
# Edition can be passed as: ./setup.sh bedrock | java (or EDITION=bedrock ./setup.sh)

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVER_DIR="$REPO_DIR/server"
HOME_DIR="${HOME:-$PWD}"

if [[ -n "${TERMUX_VERSION:-}" ]]; then
    IS_TERMUX=1
else
    IS_TERMUX=0
fi

if [[ "$IS_TERMUX" -eq 1 ]]; then
    PKG_MANAGER="pkg"
else
    PKG_MANAGER="apt"
fi

SUDO=""
if [[ "$IS_TERMUX" -eq 0 && "${EUID:-$(id -u)}" -ne 0 ]]; then
    if command -v sudo >/dev/null 2>&1; then
        SUDO="sudo"
    fi
fi

install_packages() {
    local packages=("$@")

    if [[ "$IS_TERMUX" -eq 1 ]]; then
        pkg install -y "${packages[@]}"
    else
        if [[ -n "$SUDO" ]]; then
            $SUDO apt-get update
            $SUDO apt-get install -y "${packages[@]}"
        else
            apt-get update
            apt-get install -y "${packages[@]}"
        fi
    fi
}

choose_edition() {
    local choice="${EDITION:-${1:-}}"
    local prompt_choice=""

    if [[ -z "$choice" ]]; then
        printf '%s\n' 'Choose Minecraft edition:'
        printf '%s\n' '  1) Bedrock - PocketMine-MP'
        printf '%s\n' '  2) Java - PaperMC 1.21.4'
        read -r -p 'Choice [1/2] (default 1): ' prompt_choice || true
        choice="${prompt_choice:-1}"
    fi

    case "$(printf '%s' "$choice" | tr '[:upper:]' '[:lower:]')" in
        1|bedrock|pocketmine|pocketmine-mp|pocketmine_mp|pmmp|option1|option-1)
            printf 'bedrock'
            ;;
        2|java|paper|papermc|paper-mc|papermc-1.21.4|option2|option-2)
            printf 'java'
            ;;
        *)
            printf '%s\n' "Unknown edition: $choice" >&2
            printf '%s\n' 'Choose 1/bedrock or 2/java.' >&2
            exit 1
            ;;
    esac
}

EDITION="$(choose_edition "${1:-}")"

printf '%s\n' "== mc-instant-host setup =="
printf 'Repository : %s\n' "$REPO_DIR"
if [[ "$IS_TERMUX" -eq 1 ]]; then
    printf '%s\n' 'Platform   : Android / Termux'
else
    printf '%s\n' 'Platform   : Linux'
fi
printf 'Edition    : %s\n' "$EDITION"

mkdir -p "$SERVER_DIR" "$REPO_DIR/uploads"

BASE_PACKAGES=(
    git
    wget
    curl
    tar
)

if [[ "$IS_TERMUX" -eq 1 ]]; then
    BASE_PACKAGES+=(python)
else
    BASE_PACKAGES+=(python3)
fi

if [[ "$EDITION" == "bedrock" ]]; then
    if [[ "$IS_TERMUX" -eq 1 ]]; then
        BASE_PACKAGES+=(php)
    else
        BASE_PACKAGES+=(php-cli)
    fi
else
    if [[ "$IS_TERMUX" -eq 1 ]]; then
        BASE_PACKAGES+=(openjdk-21)
    else
        BASE_PACKAGES+=(openjdk-21-jre-headless jq)
    fi
fi

printf '%s\n' '== Installing required packages =='
install_packages "${BASE_PACKAGES[@]}"

PYTHON_BIN="python3"
if ! command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python"
fi
if [[ -z "$PYTHON_BIN" ]]; then
    printf '%s\n' 'Python was not found after package installation.' >&2
    exit 1
fi

# ------------------------------ Bedrock --------------------------------------
if [[ "$EDITION" == "bedrock" ]]; then
    printf '%s\n' '== Installing PocketMine-MP (Bedrock) =='
    if [[ -x "$SERVER_DIR/start.sh" || -f "$SERVER_DIR/PocketMine-MP.phar" ]]; then
        printf '%s\n' 'PocketMine-MP already appears to be installed; skipping download.'
    else
        (
            cd "$SERVER_DIR"
            installer="pocketmine_installer.sh"
            if command -v curl >/dev/null 2>&1; then
                curl -sSL https://get.pmmp.io -o "$installer"
            else
                wget -q -O "$installer" https://get.pmmp.io
            fi
            bash "$installer"
        )
    fi

    # Fallback launcher in case the upstream installer did not create one.
    if [[ -f "$SERVER_DIR/PocketMine-MP.phar" && ! -f "$SERVER_DIR/start.sh" ]]; then
        cat > "$SERVER_DIR/start.sh" <<'EOF'
#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
exec php PocketMine-MP.phar
EOF
        chmod +x "$SERVER_DIR/start.sh"
    fi
fi

# -------------------------------- Java ---------------------------------------
if [[ "$EDITION" == "java" ]]; then
    printf '%s\n' '== Installing PaperMC 1.21.4 (Java) =='
    if [[ -f "$SERVER_DIR/server.jar" && -f "$SERVER_DIR/eula.txt" ]]; then
        printf '%s\n' 'PaperMC server.jar already exists; skipping download.'
    else
        paper_version="1.21.4"
        builds_url="https://api.papermc.io/v2/projects/paper/versions/${paper_version}/builds"
        builds_json="$(curl -fsSL "$builds_url")"

        build_number=""
        jar_name=""

        if command -v jq >/dev/null 2>&1; then
            build_number="$(printf '%s' "$builds_json" | jq -r '(.builds[-1].build // empty) | tostring')"
            jar_name="$(printf '%s' "$builds_json" | jq -r '.builds[-1].downloads.application.name // empty')"
        fi

        # Python fallback (and useful on Termux where jq is not installed).
        if [[ -z "$build_number" || "$build_number" == "null" ]]; then
            build_number="$(printf '%s' "$builds_json" | "$PYTHON_BIN" -c 'import json,sys; d=json.load(sys.stdin); b=d.get("builds") or []; print(b[-1].get("build","") if b else "")')"
        fi
        if [[ -z "$jar_name" || "$jar_name" == "null" ]]; then
            jar_name="$(printf '%s' "$builds_json" | "$PYTHON_BIN" -c 'import json,sys; d=json.load(sys.stdin); b=d.get("builds") or []; print((((b[-1].get("downloads") or {}).get("application") or {}).get("name","")) if b else "")')"
        fi

        if [[ -z "$build_number" || "$build_number" == "null" ]]; then
            printf '%s\n' 'Could not determine latest PaperMC build number.' >&2
            exit 1
        fi

        if [[ -z "$jar_name" || "$jar_name" == "null" ]]; then
            jar_name="paper-${paper_version}-${build_number}.jar"
        fi
        jar_name="${jar_name##*/}"

        download_url="https://api.papermc.io/v2/projects/paper/versions/${paper_version}/builds/${build_number}/downloads/${jar_name}"
        printf 'Downloading PaperMC build %s: %s\n' "$build_number" "$jar_name"
        curl -fsSL "$download_url" -o "$SERVER_DIR/server.jar"
        printf 'eula=true\n' > "$SERVER_DIR/eula.txt"
    fi

    if [[ ! -f "$SERVER_DIR/start.sh" ]]; then
        cat > "$SERVER_DIR/start.sh" <<'EOF'
#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
exec java -Xms1G -Xmx2G -XX:+UseG1GC -jar server.jar --nogui
EOF
        chmod +x "$SERVER_DIR/start.sh"
    fi
fi

# ---------------------------- Global command ---------------------------------

chmod +x "$REPO_DIR/mchostserverown"

if [[ "$IS_TERMUX" -eq 1 ]]; then
    BIN_DIR="${PREFIX:-$HOME_DIR/.termux}/bin"
    INSTALL_SUDO=""
else
    BIN_DIR="/usr/local/bin"
    INSTALL_SUDO="$SUDO"
fi

mkdir -p "$BIN_DIR" 2>/dev/null || {
    if [[ -n "${INSTALL_SUDO:-}" ]]; then
        $INSTALL_SUDO mkdir -p "$BIN_DIR"
    else
        mkdir -p "$BIN_DIR"
    fi
}

LINK_SRC="$REPO_DIR/mchostserverown"
LINK_DST="$BIN_DIR/mchostserverown"

if [[ "$IS_TERMUX" -eq 1 ]]; then
    ln -sf "$LINK_SRC" "$LINK_DST"
else
    if [[ -n "${INSTALL_SUDO:-}" ]]; then
        $INSTALL_SUDO ln -sf "$LINK_SRC" "$LINK_DST"
    else
        ln -sf "$LINK_SRC" "$LINK_DST"
    fi
fi

# Fallback alias for shells or environments where PATH does not include BIN_DIR.
BASHRC="$HOME_DIR/.bashrc"
touch "$BASHRC"
ALIAS_ESCAPED="${REPO_DIR//\'/\'\\\'\'}"
ALIAS_LINE="alias mchostserverown='${ALIAS_ESCAPED}/mchostserverown'"

if ! grep -Eq '(^|[[:space:]])alias[[:space:]]+mchostserverown=' "$BASHRC"; then
    {
        printf '\n# mc-instant-host\n'
        printf '%s\n' "$ALIAS_LINE"
    } >> "$BASHRC"
fi

printf '\n%s\n' 'Setup complete.'
printf 'Repository directory: %s\n' "$REPO_DIR"
printf 'Global command      : mchostserverown\n'
printf 'Installed launcher  : %s\n' "$LINK_DST"
printf '%s\n' 'If your current shell cannot find it, run: source ~/.bashrc'
printf '%s\n' 'You can also run it directly:' "$REPO_DIR/mchostserverown"
