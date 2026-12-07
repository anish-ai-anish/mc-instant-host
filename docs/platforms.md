# Platform support

`mc-instant-host` has native POSIX/Bash launchers and a native Windows PowerShell launcher. The web control panel is Python 3 standard library, and the Minecraft server itself needs Java 21 for the PaperMC edition. Bedrock needs a compatible PocketMine-MP (or other Bedrock server) installation.

## Supported targets

| Platform | Setup | Launch | Notes |
|---|---|---|---|
| Windows 10/11 x64/ARM64 | `setup.cmd` or `.\setup.ps1 -Edition java` | `mchostserverown` / `mchostserverown.cmd` | Native PowerShell implementation. Creates a per-user shim. Bedrock requires PocketMine-MP Windows `server/start.cmd`. |
| macOS Intel + Apple Silicon | `./setup.sh java` | `mchostserverown` | Homebrew recommended; setup installs Bash 4+, Python, Java 21, PaperMC. Both `.bashrc` and `.zshrc` fallback aliases. |
| Linux x86_64 / ARM64 / ARMv7 | `./setup.sh java` | `mchostserverown` | apt, dnf, yum, pacman, zypper, apk, or HarmonyOS/Termux `pkg`; OpenJDK 21 package or official Temurin fallback. |
| Raspberry Pi OS 32/64-bit | `./setup.sh java` | `mchostserverown` | Raspberry Pi 4/5 or newer recommended; **64-bit OS + at least 2 GB RAM** is recommended. `arm`, `aarch64`, and `x86_64` detected. Java 21 can be downloaded per CPU when distro packages are unavailable. |
| Android Termux | `./setup.sh java` or `bedrock` | `mchostserverown` | Package `openjdk-21`, PHP, PocketMine-MP, etc. depend on Termux package availability. |
| HarmonyOS | `./setup.sh java` in a supported Linux-compatible userspace/container, or Windows/Linux remote | `mchostserverown`, or remote browser/SSH forwarding | See **HarmonyOS** below. |

Architectures handled explicitly include `x86_64`/`amd64`, `aarch64`/`arm64`, ARMv7/ARMv6, `ppc64le`, and `s390x` where Java 21 + PaperMC/PocketMine-MP are available. We do not claim hardware testing on every CPU or distro.

## Install examples

### Windows PowerShell

```powershell
git clone https://github.com/anish-ai-anish/mc-instant-host.git
cd mc-instant-host
.\setup.ps1 -Edition java
mchostserverown
```

If Windows blocks scripts, run PowerShell with `-ExecutionPolicy Bypass`, or use `setup.cmd`. This changes no machine-wide execution policy.

Bedrock PocketMine-MP Windows users can place PocketMine-MP's `start.cmd`, `PocketMine-MP.phar`, and PHP `bin` in `server/`, then run:

```powershell
.\setup.ps1 -Edition bedrock -SkipPackages
mchostserverown
```

### macOS / Linux / Raspberry Pi

```bash
git clone https://github.com/anish-ai-anish/mc-instant-host.git
cd mc-instant-host
./setup.sh java
mchostserverown
```

On macOS, restart the terminal or run `source ~/.zshrc`; on Bash, `source ~/.bashrc`. Raspberry Pi OS users should prefer a 64-bit image for PaperMC 1.21.4. If the distro has no Java 21 package, setup attempts an official Temurin JRE in `.runtime/java21`. If automatic download is blocked, install Temurin/OpenJDK 21 and set `MCHOST_JAVA_BIN` to its `java` executable or `JAVA_HOME`, then rerun `SKIP_PACKAGES=1 ./setup.sh java`.

### Offline / already-installed prerequisites

```bash
SKIP_PACKAGES=1 ./setup.sh java
```

PowerShell:

```powershell
.\setup.ps1 -Edition java -SkipPackages
```

## HarmonyOS

There are two practical routes; native HarmonyOS sandboxes differ by device and release:

1. **HarmonyOS PC / OpenHarmony Linux-compatible userspace / Linux container or VM.** Install Bash, Python 3, `curl`, `wget`, `tar`, `git`, and Java 21. Run `./setup.sh java`. The script recognizes HarmonyOS/OpenHarmony `uname` names where exposed and uses `pkg`, `apt-get`, `dnf`, `pacman`, `zypper`, or `apk` when present. Use `SKIP_PACKAGES=1` when packages are preinstalled or the package manager is unavailable. No `sudo`, `/usr`, `/etc`, or `/tmp` paths are required if a Linux environment supplies normal equivalents; this repository uses `$TMPDIR` for its Java download when set.
2. **HarmonyOS phone/tablet or HarmonyOS NEXT without Linux userspace.** A native Bash + Python + Java 21 Minecraft server cannot run just by adding these shell files. Use a supported Linux VM/container if your device permits it, or run `mc-instant-host` on Windows/macOS/Linux/Raspberry Pi. A HarmonyOS browser can use the web control panel remotely.

### HarmonyOS remote access (works from a HarmonyOS browser)

On a supported host:

```bash
MCHOST_DIR="$HOME/mc-instant-host" mchostserverown
```

The terminal prints `http://127.0.0.1:8765/?token=...`. It is intentionally loopback-only. From another device, forward it securely instead of exposing port 8765 publicly:

```bash
ssh -L 8765:127.0.0.1:8765 user@host
```

Open `http://127.0.0.1:8765/?token=...` in HarmonyOS. For the Minecraft game itself, use a HarmonyOS client only if it is protocol-compatible; PaperMC requires a Java Edition client, while Bedrock requires a Bedrock-compatible client. HarmonyOS app sandboxes cannot be assumed to run a server.

## Feature checks on a new platform

```bash
bash -n mchostserverown setup.sh
python3 -m py_compile control_panel.py curseforge_install.py world_backup.py
mchostserverown backup-help
mchostserverown curseforge --help-full
```

Windows PowerShell:

```powershell
mchostserverown curseforge --help-full
mchostserverown backup-help
```

A successful syntax check is not the same as launching Minecraft. Test PaperMC startup, world creation, packs, ports, persistence, and Ctrl+C shutdown on the actual OS/CPU. Check whether Java 21, server-compatible packs, Bedrock/PocketMine-MP binaries, firewall rules, tunnels, and memory are available.
