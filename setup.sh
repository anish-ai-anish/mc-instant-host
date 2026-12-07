#!/usr/bin/env bash
set -euo pipefail

# mc-instant-host setup for Termux/Android, HarmonyOS Linux-compatible userspace,
# Linux, Raspberry Pi, macOS, and Windows-compatible shells. Native Windows has
# setup.ps1. Edition can be passed as: ./setup.sh bedrock | java
# or EDITION=java ./setup.sh. Use SKIP_PACKAGES=1 when prerequisites are preinstalled.

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVER_DIR="$REPO_DIR/server"
HOME_DIR="${HOME:-$PWD}"
SKIP_PACKAGES="${SKIP_PACKAGES:-0}"

OS_RAW="$(uname -s 2>/dev/null || printf 'Linux')"
ARCH="$(uname -m 2>/dev/null || printf 'unknown')"
IS_TERMUX=0
OS_KIND="linux"
PLATFORM_LABEL="Linux"

if [[ -n "${TERMUX_VERSION:-}" ]]; then
    IS_TERMUX=1
    OS_KIND="termux"
    PLATFORM_LABEL="Android / Termux"
elif [[ "$OS_RAW" == "Darwin" ]]; then
    OS_KIND="macos"
    PLATFORM_LABEL="macOS"
elif [[ "$OS_RAW" == *Harmony* || "$OS_RAW" == *HarmonyOS* || "$OS_RAW" == *OpenHarmony* || "$OS_RAW" == *OHOS* ]]; then
    OS_KIND="harmonyos"
    PLATFORM_LABEL="HarmonyOS (Linux-compatible userspace)"
fi

# Raspberry Pi remains the normal Linux path; identify it for clearer output.
if [[ "$OS_KIND" == "linux" && -r /proc/device-tree/model ]]; then
    device_model="$(tr -d '\0' < /proc/device-tree/model 2>/dev/null | head -c 200 || true)"
    if printf '%s' "$device_model" | grep -qi 'raspberry'; then
        PLATFORM_LABEL="Raspberry Pi / Linux ($ARCH)"
    fi
fi

PKG_MANAGER=""
if [[ "$IS_TERMUX" -eq 1 ]]; then
    PKG_MANAGER="pkg"
elif [[ "$OS_KIND" == "macos" ]]; then
    if command -v brew >/dev/null 2>&1; then
        PKG_MANAGER="brew"
    fi
elif command -v apt-get >/dev/null 2>&1; then
    PKG_MANAGER="apt-get"
elif command -v dnf >/dev/null 2>&1; then
    PKG_MANAGER="dnf"
elif command -v yum >/dev/null 2>&1; then
    PKG_MANAGER="yum"
elif command -v pacman >/dev/null 2>&1; then
    PKG_MANAGER="pacman"
elif command -v zypper >/dev/null 2>&1; then
    PKG_MANAGER="zypper"
elif command -v apk >/dev/null 2>&1; then
    PKG_MANAGER="apk"
elif command -v pkg >/dev/null 2>&1; then
    PKG_MANAGER="pkg"
fi

SUDO=""
if [[ "$IS_TERMUX" -eq 0 && "${EUID:-$(id -u)}" -ne 0 ]]; then
    if command -v sudo >/dev/null 2>&1; then
        SUDO="sudo"
    fi
fi

run_sudo() {
    if [[ -n "$SUDO" ]]; then
        $SUDO "$@"
    else
        "$@"
    fi
}

install_packages() {
    local packages=("$@")
    [[ ${#packages[@]} -gt 0 ]] || return 0

    if [[ -z "$PKG_MANAGER" ]]; then
        printf '%s\n' 'No supported package manager found.' >&2
        printf '%s\n' 'Install the prerequisites manually, then rerun with SKIP_PACKAGES=1.' >&2
        printf 'Required commands: git, bash, python3, curl, wget, tar; Java edition also needs Java 21.\n' >&2
        return 1
    fi

    case "$PKG_MANAGER" in
        pkg)
            pkg install -y "${packages[@]}"
            ;;
        brew)
            brew install "${packages[@]}"
            ;;
        apt-get)
            run_sudo apt-get update
            run_sudo apt-get install -y "${packages[@]}"
            ;;
        dnf)
            run_sudo dnf install -y "${packages[@]}"
            ;;
        yum)
            run_sudo yum install -y "${packages[@]}"
            ;;
        pacman)
            run_sudo pacman -Sy --noconfirm "${packages[@]}"
            ;;
        zypper)
            run_sudo zypper --non-interactive install "${packages[@]}"
            ;;
        apk)
            run_sudo apk add "${packages[@]}"
            ;;
        *)
            printf 'Unsupported package manager: %s\n' "$PKG_MANAGER" >&2
            return 1
            ;;
    esac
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
printf 'Platform   : %s\n' "$PLATFORM_LABEL"
printf 'Architecture: %s\n' "$ARCH"
printf 'Package mgr : %s\n' "${PKG_MANAGER:-none (SKIP_PACKAGES/manual)}"
printf 'Edition    : %s\n' "$EDITION"

mkdir -p "$SERVER_DIR" "$REPO_DIR/uploads"

# Package lists are intentionally portable across apt/dnf/pacman/zypper/apk,
# Homebrew, Termux pkg, Raspberry Pi OS, and Linux-compatible HarmonyOS.
BASE_PACKAGES=(git wget curl tar)
if [[ "$IS_TERMUX" -eq 1 ]]; then
    BASE_PACKAGES+=(python)
elif [[ "$OS_KIND" == "macos" ]]; then
    BASE_PACKAGES=(git wget curl python bash)  # tar is supplied with macOS; Homebrew uses python.
else
    BASE_PACKAGES+=(python3)
fi

if [[ "$EDITION" == "bedrock" ]]; then
    if [[ "$IS_TERMUX" -eq 1 || "$OS_KIND" == "macos" || "$OS_KIND" == "harmonyos" ]]; then
        BASE_PACKAGES+=(php)
    elif [[ "$PKG_MANAGER" == "apt-get" ]]; then
        BASE_PACKAGES+=(php-cli)
    else
        BASE_PACKAGES+=(php-cli)
    fi
else
    if [[ "$PKG_MANAGER" == "apt-get" || "$PKG_MANAGER" == "dnf" || "$PKG_MANAGER" == "yum" || "$PKG_MANAGER" == "zypper" || "$PKG_MANAGER" == "pkg" ]]; then
        BASE_PACKAGES+=(jq)
    fi
fi

if [[ "$SKIP_PACKAGES" != "1" ]]; then
    printf '%s\n' '== Installing required packages =='
    install_packages "${BASE_PACKAGES[@]}"
else
    printf '%s\n' '== Skipping package installation (SKIP_PACKAGES=1) =='
fi

PYTHON_BIN="python3"
if ! command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python"
fi
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    printf '%s\n' 'Python 3 was not found after package installation.' >&2
    exit 1
fi

java_major() {
    local first version major
    if ! command -v java >/dev/null 2>&1; then
        printf '0'
        return 0
    fi

    first="$(java -version 2>&1 | head -n 1 || true)"
    version="$(printf '%s\n' "$first" | sed -nE 's/.*version "([^"]+)".*/\1/p' | head -n 1 || true)"
    if [[ -z "$version" ]]; then
        printf '0'
        return 0
    fi
    if [[ "$version" == 1.* ]]; then
        major="${version#1.}"
        major="${major%%.*}"
    else
        major="${version%%.*}"
    fi
    if [[ ! "$major" =~ ^[0-9]+$ ]]; then
        major=0
    fi
    printf '%s' "$major"
}

adoptium_arch() {
    case "$ARCH" in
        x86_64|amd64) printf 'x64' ;;
        aarch64|arm64) printf 'aarch64' ;;
        armv7l|armv7|armhf|armv6l|arm) printf 'arm' ;;
        ppc64le) printf 'ppc64le' ;;
        s390x) printf 's390x' ;;
        *) return 1 ;;
    esac
}

install_java_21_with_packages() {
    if [[ "$IS_TERMUX" -eq 1 ]]; then
        if pkg install -y openjdk-21; then return 0; fi
    elif [[ "$OS_KIND" == "macos" ]]; then
        if command -v brew >/dev/null 2>&1 && brew install openjdk@21; then
            if [[ -d "$(brew --prefix openjdk@21 2>/dev/null || printf '')/bin" ]]; then
                export PATH="$(brew --prefix openjdk@21)/bin:$PATH"
            fi
            return 0
        fi
    elif [[ "$PKG_MANAGER" == "apt-get" ]]; then
        local pkg
        for pkg in openjdk-21-jre-headless openjdk-21-jre openjdk-21-jdk-headless; do
            if command -v apt-cache >/dev/null 2>&1 && ! apt-cache show "$pkg" >/dev/null 2>&1; then
                continue
            fi
            if install_packages "$pkg"; then return 0; fi
        done
    elif [[ "$PKG_MANAGER" == "dnf" ]]; then
        if install_packages java-21-openjdk-headless; then return 0; fi
    elif [[ "$PKG_MANAGER" == "yum" ]]; then
        if install_packages java-21-openjdk-headless; then return 0; fi
    elif [[ "$PKG_MANAGER" == "pacman" ]]; then
        if install_packages jdk21-openjdk; then return 0; fi
    elif [[ "$PKG_MANAGER" == "zypper" ]]; then
        if install_packages java-21-openjdk-headless; then return 0; fi
    elif [[ "$PKG_MANAGER" == "apk" ]]; then
        if install_packages openjdk21-jre-headless; then return 0; fi
    fi
    return 1
}

install_adoptium_java21() {
    [[ "$OS_KIND" == "linux" || "$OS_KIND" == "harmonyos" ]] || return 1
    command -v curl >/dev/null 2>&1 || return 1
    command -v tar >/dev/null 2>&1 || return 1

    local adoptium_architecture api_json package_url tmp_dir archive java_home
    adoptium_architecture="$(adoptium_arch)" || return 1
    api_json="$(curl -fsSL "https://api.adoptium.net/v3/assets/latest/21/hotspot?architecture=${adoptium_architecture}&image_type=jre&os=linux&vendor=eclipse")" || return 1

    package_url=""
    if command -v jq >/dev/null 2>&1; then
        package_url="$(printf '%s' "$api_json" | jq -r '.[0].binary.package.link // empty' 2>/dev/null || true)"
    fi
    if [[ -z "$package_url" || "$package_url" == "null" ]]; then
        package_url="$(printf '%s' "$api_json" | "$PYTHON_BIN" -c 'import json,sys; d=json.load(sys.stdin); print(d[0].get("binary",{}).get("package",{}).get("link","") if d else "")' 2>/dev/null || true)"
    fi
    [[ -n "$package_url" && "$package_url" != "null" ]] || return 1

    java_home="$REPO_DIR/.runtime/java21"
    if [[ -x "$java_home/bin/java" ]]; then return 0; fi
    mkdir -p "$java_home"

    tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/mchost-java.XXXXXX")"
    archive="$tmp_dir/temurin-jre.tar.gz"
    if curl -fsSL "$package_url" -o "$archive" && tar -xzf "$archive" -C "$java_home" --strip-components=1; then
        rm -rf "$tmp_dir"  # created by mktemp above; safe to remove
        if [[ -x "$java_home/bin/java" ]]; then
            printf 'Installed a local Temurin Java 21 runtime in %s\n' "$java_home"
            return 0
        fi
    fi
    rm -rf "$tmp_dir"  # created by mktemp above; safe to remove
    return 1
}

ensure_java_21() {
    if (( $(java_major) >= 21 )); then return 0; fi

    printf '%s\n' 'Java 21 was not found; trying supported system packages...'
    if [[ "$SKIP_PACKAGES" != "1" ]]; then
        if install_java_21_with_packages && (( $(java_major) >= 21 )); then return 0; fi
    fi

    # Raspberry Pi OS and older distros may not package OpenJDK 21. Fetch an
    # official Temurin JRE for this CPU into the repository's ignored runtime dir.
    if install_adoptium_java21; then
        if [[ -x "$REPO_DIR/.runtime/java21/bin/java" ]]; then return 0; fi
    fi

    # A just-installed JRE may require a shell PATH refresh; check PATH once more.
    if (( $(java_major) >= 21 )); then return 0; fi
    if [[ -x "$REPO_DIR/.runtime/java21/bin/java" ]]; then return 0; fi

    printf '%s\n' 'Java 21 could not be installed automatically.' >&2
    printf '%s\n' 'Install Temurin/OpenJDK 21, set JAVA_HOME or MCHOST_JAVA_BIN, then rerun.' >&2
    printf 'Architecture: %s; platform: %s\n' "$ARCH" "$PLATFORM_LABEL" >&2
    return 1
}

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
    ensure_java_21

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
REPO_ROOT="$(cd .. && pwd)"
JAVA_BIN="${MCHOST_JAVA_BIN:-}"
if [[ -z "$JAVA_BIN" && -x "$REPO_ROOT/.runtime/java21/bin/java" ]]; then
    JAVA_BIN="$REPO_ROOT/.runtime/java21/bin/java"
elif [[ -z "$JAVA_BIN" && -n "${JAVA_HOME:-}" && -x "$JAVA_HOME/bin/java" ]]; then
    JAVA_BIN="$JAVA_HOME/bin/java"
fi
JAVA_BIN="${JAVA_BIN:-java}"
exec "$JAVA_BIN" -Xms1G -Xmx2G -XX:+UseG1GC -jar server.jar --nogui
EOF
        chmod +x "$SERVER_DIR/start.sh"
    fi

    # Native Windows launchers for an already-downloaded server.jar.
    if [[ ! -f "$SERVER_DIR/start.cmd" ]]; then
        cat > "$SERVER_DIR/start.cmd" <<'EOF'
@echo off
cd /d "%~dp0"
java -Xms1G -Xmx2G -XX:+UseG1GC -jar server.jar --nogui
EOF
    fi
    if [[ ! -f "$SERVER_DIR/start.ps1" ]]; then
        cat > "$SERVER_DIR/start.ps1" <<'EOF'
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$JavaBin = if ($env:MCHOST_JAVA_BIN) { $env:MCHOST_JAVA_BIN } else { 'java' }
& $JavaBin -Xms1G -Xmx2G '-XX:+UseG1GC' -jar server.jar --nogui
EOF
    fi
fi

# ---------------------------- Global command ---------------------------------

chmod +x "$REPO_DIR/mchostserverown"

if [[ "$IS_TERMUX" -eq 1 ]]; then
    BIN_DIR="${PREFIX:-$HOME_DIR/.termux}/bin"
    INSTALL_SUDO=""
elif [[ "$OS_KIND" == "macos" ]]; then
    BIN_DIR="/usr/local/bin"
    INSTALL_SUDO="$SUDO"
elif [[ "$OS_KIND" == "harmonyos" ]]; then
    BIN_DIR="$HOME_DIR/.local/bin"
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
    # Termux has no /usr/bin/env; a POSIX shim re-executes Bash explicitly.
    LINK_SRC_SHELL_QUOTED="$(printf '%q' "$LINK_SRC")"
    LINK_SHIM_TMP="$LINK_DST.mchostserverown.tmp.$$"
    cat > "$LINK_SHIM_TMP" <<EOF
#!/bin/sh
exec bash $LINK_SRC_SHELL_QUOTED "\$@"
EOF
    chmod +x "$LINK_SHIM_TMP"
    mv -f "$LINK_SHIM_TMP" "$LINK_DST"
elif [[ -n "${INSTALL_SUDO:-}" ]]; then
    $INSTALL_SUDO ln -sf "$LINK_SRC" "$LINK_DST"
else
    ln -sf "$LINK_SRC" "$LINK_DST"
fi

# Fallback alias for shells or environments where PATH does not include BIN_DIR.
BASHRC="$HOME_DIR/.bashrc"
touch "$BASHRC"
if [[ "$IS_TERMUX" -eq 1 ]]; then
    ALIAS_TARGET="$LINK_DST"
else
    ALIAS_TARGET="$REPO_DIR/mchostserverown"
fi
ALIAS_ESCAPED="${ALIAS_TARGET//\'/\'\\\'\'}"
ALIAS_LINE="alias mchostserverown='${ALIAS_ESCAPED}'"

if ! grep -Eq '(^|[[:space:]])alias[[:space:]]+mchostserverown=' "$BASHRC"; then
    {
        printf '\n# mc-instant-host\n'
        printf '%s\n' "$ALIAS_LINE"
    } >> "$BASHRC"
fi

# macOS uses zsh by default; add a fallback alias there too.
if [[ "$OS_KIND" == "macos" && ! -f "$HOME_DIR/.zshrc" ]]; then
    touch "$HOME_DIR/.zshrc"
fi
if [[ "$OS_KIND" == "macos" ]]; then
    if ! grep -Eq '(^|[[:space:]])alias[[:space:]]+mchostserverown=' "$HOME_DIR/.zshrc"; then
        {
            printf '\n# mc-instant-host\n'
            printf '%s\n' "$ALIAS_LINE"
        } >> "$HOME_DIR/.zshrc"
    fi
fi

printf '\n%s\n' 'Setup complete.'
printf 'Repository directory: %s\n' "$REPO_DIR"
printf 'Global command      : mchostserverown\n'
printf 'Installed launcher  : %s\n' "$LINK_DST"
printf '%s\n' 'If your current shell cannot find it, restart it or run: source ~/.bashrc'
printf '%s\n' 'macOS zsh users can run: source ~/.zshrc'
printf '%s\n' 'You can also run it directly:' "$REPO_DIR/mchostserverown"
