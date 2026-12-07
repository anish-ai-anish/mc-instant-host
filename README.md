# mc-instant-host

Self-host a Minecraft server from Android (Termux) or Linux with a local browser control panel and live terminal telemetry.

## 5-6 Steps

1. **Clone the repository**
   ```bash
   git clone https://github.com/anish-ai-anish/mc-instant-host.git
   cd mc-instant-host
   ```

2. **Run setup**
   ```bash
   ./setup.sh
   ```
   Choose **Bedrock - PocketMine-MP** or **Java - PaperMC 1.21.4**. Setup installs requirements, downloads the selected server, and installs `mchostserverown`.

3. **Start the control panel**
   ```bash
   mchostserverown
   ```
   (If your shell has not reloaded yet, run `source ~/.bashrc`, or use `./mchostserverown`.)

4. **Type `-login`** at the `>` prompt. Use `-exit`, `exit`, or `quit` to leave.

5. **Complete the browser steps**: **Login** (or first-time admin setup) → **Create Domain** → **World Creator & Host**. Choose an IP/port, create or import a world, optionally upload resource/behavior packs, then press **Create World & Host**.

6. **Run it again** in your terminal:
   ```bash
   mchostserverown
   ```
   The server starts in `server/`, output goes to `.mc_live.log`, and live status/PID, uptime, RAM, CPU, players, ping, and recent logs refresh in place. Press **Ctrl+C** to stop cleanly.

**Notes:** Bedrock defaults to port `19132`; Java defaults to `25565`. Local/interface IPs can be selected directly; public internet access may need port forwarding or a tunnel such as playit.gg. Re-running `mchostserverown` starts from the saved domain/world configuration after `.host_ready` is set.

## Upgrade: CurseForge Mods / Plugins

Add a CurseForge **project link**, a specific **file link** (`.../files/<fileId>`), project ID/slug, or a direct permitted download URL. Choose `plugins`, `mods`, `resource_packs`, `behavior_packs`, `worlds`, or `datapacks`; required CurseForge dependencies are installed recursively when CurseForge permits API access. Checksums supplied by CurseForge are verified, existing files are never overwritten, and downloaded files are not executed by the installer.

```bash
# Paste any permitted CurseForge share link; choose your destination.
mchostserverown curseforge https://www.curseforge.com/minecraft/bukkit-plugins/essentialsx plugins

# Pin an exact CurseForge file and skip optional/extra dependency recursion only if desired.
mchostserverown curseforge https://www.curseforge.com/minecraft/mc-mods/sodium/files/1234567 mods --file-id 1234567
mchostserverown curseforge https://www.curseforge.com/minecraft/mc-mods/sodium mods --no-dependencies

# Same installer in the browser control panel: CurseForge Mods / Plugins page.
```

CurseForge project/file lookup requires a CurseForge API key:

```bash
export CURSEFORGE_API_KEY="your-key"
# or, with restrictive permissions, write it to .curseforge_api_key
```

Create an API key at <https://console.curseforge.com/>. Direct permitted download URLs do not need an API key. **CurseForge authors can disable third-party API downloads**, files may require manual download, and `downloadUrl` may be `null`; this tool reports that instead of bypassing restrictions. It will not fetch from unrelated mirrors.

Compatibility still matters: this setup's Java server is **PaperMC**, which needs Bukkit/Spigot/Paper plugins, not ordinary Fabric/Forge/NeoForge mods. Bedrock packs need matching Bedrock-compatible packs. A CurseForge file can download successfully yet fail to load unless you choose a server-compatible project/file and the required Minecraft version/loader. `MCHOST_MINECRAFT_VERSION` (default `1.21.4`) is used when ranking compatible file versions; `--file-id` / a `/files/<fileId>` link selects an exact file.

The web control panel exposes this at `/curseforge?token=...` while it is running, or use `mchostserverown curseforge` / `mchostserverown curseforge-install`. `mchostserverown backup-help` / backup commands remain available.

## Upgrade: Safe World Backups

Create a timestamped ZIP snapshot (all worlds, or one named world):

```bash
mchostserverown backup                 # back up every world in server/worlds/
mchostserverown backup MyWorld         # back up one world
mchostserverown backups                # list saved backups in backups/
```

Restore into a **new** world without overwriting anything:

```bash
mchostserverown restore backups/MyWorld-20261207-130000.zip MyWorldRestored
```

Then set `level-name=MyWorldRestored` in `server/server.properties` if you want to launch the restored world. Restore refuses to replace an existing world. Stop the server (or flush/save it) before backing up live worlds. Archives reject unsafe paths; backup creation skips symbolic links. `mchostserverown backup-help` shows backup commands.
