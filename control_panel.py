#!/usr/bin/env python3
"""Local, standard-library-only web control panel for mc-instant-host."""

from __future__ import annotations

import html
import io
import json
import os
import re
import secrets
import shutil
import socket
import socketserver
import subprocess
import threading
import urllib.parse
import zipfile
from email import policy as email_policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HOST = "127.0.0.1"
PORT = 8765
RUN_TOKEN = secrets.token_urlsafe(16)

BASE_DIR = Path(__file__).resolve().parent
SERVER_DIR = BASE_DIR / "server"
WORLDS_DIR = SERVER_DIR / "worlds"
RESOURCE_PACKS_DIR = SERVER_DIR / "resource_packs"
BEHAVIOR_PACKS_DIR = SERVER_DIR / "behavior_packs"

ADMIN_CREDS_FILE = BASE_DIR / ".admin_creds"
SESSION_ACTIVE_FILE = BASE_DIR / ".session_active"
DOMAIN_CONFIG_FILE = BASE_DIR / ".domain_config.json"
HOST_READY_FILE = BASE_DIR / ".host_ready"
SERVER_PROPERTIES_FILE = SERVER_DIR / "server.properties"

ALLOWED_GAMEMODES = ("survival", "creative", "adventure")
ALLOWED_DIFFICULTIES = ("peaceful", "easy", "normal", "hard")
ALLOWED_EDITIONS = ("bedrock", "java")
WORLD_UPLOAD_EXTENSIONS = (".zip", ".mcworld")
PACK_UPLOAD_EXTENSIONS = (".mcpack", ".mcaddon", ".zip")

CSS = r"""
:root { color-scheme: dark; }
* { box-sizing: border-box; }
html { min-height: 100%; background: #090d16; }
body {
    margin: 0;
    min-height: 100vh;
    color: #e5eefb;
    font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    background:
        radial-gradient(circle at top left, rgba(56, 189, 248, 0.16), transparent 34rem),
        radial-gradient(circle at bottom right, rgba(99, 102, 241, 0.18), transparent 32rem),
        linear-gradient(145deg, #090d16 0%, #111827 48%, #0f172a 100%);
    padding: clamp(14px, 4vw, 34px);
}
body::before {
    content: "";
    position: fixed;
    inset: 0;
    pointer-events: none;
    background-image:
        linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px);
    background-size: 34px 34px;
    mask-image: linear-gradient(to bottom, rgba(0,0,0,0.5), transparent);
}
.container { max-width: 880px; margin: 0 auto; position: relative; z-index: 1; }
.card, .glass {
    background: rgba(30, 41, 59, 0.58); /* #1e293b glass */
    border: 1px solid rgba(255, 255, 255, 0.13);
    border-radius: 24px;
    box-shadow: 0 24px 80px rgba(0, 0, 0, 0.38), inset 0 1px 0 rgba(255,255,255,0.08);
    backdrop-filter: blur(20px);
    -webkit-backdrop-filter: blur(20px);
    padding: clamp(18px, 4vw, 32px);
}
h1 { margin: 0 0 8px; font-size: clamp(1.55rem, 5vw, 2.25rem); letter-spacing: -0.035em; }
h2 { margin: 24px 0 12px; font-size: 1.1rem; }
p { color: #b8c7d9; line-height: 1.55; }
.muted { color: #9fb0c4; font-size: 0.94rem; }
.badge {
    display: inline-flex; align-items: center; gap: 8px;
    border: 1px solid rgba(125, 211, 252, 0.25); border-radius: 999px;
    padding: 6px 11px; margin-bottom: 16px; color: #bae6fd;
    background: rgba(14, 165, 233, 0.12); font-size: 0.82rem;
}
.grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
label { display: grid; gap: 7px; margin: 12px 0; color: #d8e4f1; font-weight: 650; font-size: 0.94rem; }
.label-note { color: #93a4b8; font-size: 0.82rem; font-weight: 450; }
input, select, button { font: inherit; }
input, select {
    width: 100%; min-height: 46px; border-radius: 14px; border: 1px solid rgba(255,255,255,0.14);
    background: rgba(15, 23, 42, 0.72); color: #f8fafc; padding: 10px 12px; outline: none;
    box-shadow: inset 0 1px 0 rgba(255,255,255,0.04); transition: border-color .18s, box-shadow .18s, background .18s;
}
input::placeholder { color: #718196; }
input:focus, select:focus { border-color: #7dd3fc; box-shadow: 0 0 0 4px rgba(56,189,248,0.13); background: rgba(15,23,42,0.9); }
input[type="file"] { padding: 10px; color: #b8c7d9; }
input[type="file"]::file-selector-button {
    margin-right: 12px; border: 1px solid rgba(255,255,255,0.14); border-radius: 999px;
    background: rgba(255,255,255,0.08); color: #e0f2fe; padding: 8px 12px; cursor: pointer;
}
.ip-row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; }
button {
    border: 0; border-radius: 16px; min-height: 48px; padding: 11px 16px; margin-top: 16px;
    color: #06111f; background: linear-gradient(135deg, #bae6fd, #7dd3fc 42%, #818cf8);
    font-weight: 800; cursor: pointer; box-shadow: 0 14px 34px rgba(56,189,248,0.18);
    transition: transform .16s, filter .16s, box-shadow .16s;
}
button:hover { transform: translateY(-1px); filter: brightness(1.06); }
button:active { transform: translateY(0); }
button.secondary { color: #dbeafe; background: rgba(255,255,255,0.08); box-shadow: none; border: 1px solid rgba(255,255,255,0.12); }
.tabs { display: flex; flex-wrap: wrap; gap: 8px; margin: 18px 0 8px; }
.tabs button { margin: 0; min-height: 42px; padding: 9px 14px; border-radius: 999px; color: #b8c7d9; background: rgba(255,255,255,0.07); box-shadow: none; border: 1px solid rgba(255,255,255,0.11); }
.tabs button.active { color: #06111f; background: #bae6fd; border-color: transparent; }
.panel-section { border-top: 1px solid rgba(255,255,255,0.10); margin-top: 18px; padding-top: 8px; }
.error { border: 1px solid rgba(248,113,113,0.45); background: rgba(127,29,29,0.35); color: #fecaca; border-radius: 16px; padding: 12px 14px; margin: 14px 0; }
.success { border: 1px solid rgba(74,222,128,0.38); background: rgba(20,83,45,0.32); color: #bbf7d0; border-radius: 16px; padding: 12px 14px; }
code { color: #bae6fd; background: rgba(15,23,42,0.72); border-radius: 8px; padding: 2px 6px; }
[hidden] { display: none !important; }
.footer-note { margin-top: 18px; font-size: 0.86rem; color: #93a4b8; }
@media (max-width: 680px) {
    body { padding: 12px; }
    .grid, .ip-row { grid-template-columns: 1fr; }
    .card, .glass { border-radius: 20px; padding: 18px; }
}
"""


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def render_page(title: str, content: str, script: str = "") -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)} · mc-instant-host</title>
<style>{CSS}</style>
</head>
<body>
<main class="container">
<section class="card glass" aria-label="{esc(title)}">
{content}
</section>
</main>
{script}
</body>
</html>"""


def token_query(token: str) -> str:
    return urllib.parse.quote(token, safe="")


def token_path(path: str, token: str) -> str:
    return f"{path}?token={token_query(token)}"


def render_error(error: str) -> str:
    return f'<div class="error" role="alert">{esc(error)}</div>' if error else ""


def render_login(token: str, error: str = "") -> str:
    first_time = not ADMIN_CREDS_FILE.exists()
    title = "First-Time Admin Setup" if first_time else "Admin Login"
    subtitle = (
        "Create your local administrator username and password."
        if first_time
        else "Sign in with your local administrator credentials."
    )
    submit_text = "Create Admin & Continue" if first_time else "Login"
    content = f"""
<span class="badge">mc-instant-host · local control</span>
<h1>{esc(title)}</h1>
<p>{esc(subtitle)}</p>
{render_error(error)}
<form method="post" action="{esc(token_path('/login', token))}">
    <label>Username
        <input name="username" type="text" autocomplete="username" required maxlength="80" autofocus>
    </label>
    <label>Password
        <input name="password" type="password" autocomplete="{'new-password' if first_time else 'current-password'}" required maxlength="200">
    </label>
    <button type="submit">{esc(submit_text)}</button>
</form>
<p class="footer-note">This panel listens only on 127.0.0.1. A fresh random access token is required for every run.</p>
"""
    return render_page(title, content)


def local_ipv4_addresses() -> list[str]:
    addresses: list[str] = []

    def add_address(value: str | None) -> None:
        if not value:
            return
        value = value.strip()
        if value in addresses:
            return
        try:
            packed = socket.inet_aton(value)
        except OSError:
            return
        # inet_aton accepts some shorthand forms; require a dotted quad.
        if value.count(".") != 3:
            return
        if packed:
            addresses.append(value)

    add_address("0.0.0.0")
    add_address("127.0.0.1")

    # Outbound interface IPv4. A UDP connect does not send application data.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            add_address(probe.getsockname()[0])
    except OSError:
        pass

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            add_address(info[4][0])
    except OSError:
        pass

    # Preserve insertion order while always exposing local + anycast options.
    return list(dict.fromkeys(addresses)) or ["0.0.0.0", "127.0.0.1"]


def render_domain(token: str, error: str = "") -> str:
    ip_options = local_ipv4_addresses()
    preferred = next(
        (addr for addr in ip_options if addr not in ("0.0.0.0", "127.0.0.1")),
        "127.0.0.1",
    )
    options_html = "\n".join(
        f'<option value="{esc(addr)}"{" selected" if addr == preferred else ""}>{esc(addr)}</option>'
        for addr in ip_options
    )

    content = f"""
<span class="badge">Step 1 of 2</span>
<h1>Create Domain</h1>
<p>Choose where your Minecraft server will listen. You can pick a detected device address or type your own IP.</p>
{render_error(error)}
<form method="post" action="{esc(token_path('/domain', token))}">
    <label>Domain / Server Name
        <input name="server_name" type="text" required maxlength="120" value="Minecraft Server" placeholder="My Minecraft Server">
    </label>
    <div class="grid">
        <label>Edition
            <select name="edition" id="edition">
                <option value="bedrock" selected>Bedrock (PocketMine-MP)</option>
                <option value="java">Java (PaperMC 1.21.4)</option>
            </select>
        </label>
        <label>Port
            <input name="port" id="port" type="number" min="1" max="65535" value="19132" required>
        </label>
    </div>
    <label>Detected IPv4 Address
        <select name="ip_choice" id="ipChoice">
            {options_html}
        </select>
    </label>
    <label>IP Address <span class="label-note">(choose above or type your own)</span>
        <input name="ip" id="ipInput" type="text" required value="{esc(preferred)}" placeholder="0.0.0.0, 127.0.0.1, or your device IP">
    </label>
    <p class="muted">Binding works for local or interface IPs on this device. Public external access may require port forwarding or a tunnel such as playit.gg.</p>
    <button type="submit">Continue to World Creator</button>
</form>
"""
    script = r"""
<script>
(function () {
    const choice = document.getElementById('ipChoice');
    const input = document.getElementById('ipInput');
    const edition = document.getElementById('edition');
    const port = document.getElementById('port');
    let portTouched = false;

    if (choice && input) {
        choice.value = input.value || choice.value;
        choice.addEventListener('change', function () { input.value = choice.value; });
        input.addEventListener('input', function () {
            if (choice.querySelector('option[value="' + CSS.escape(input.value) + '"]')) {
                choice.value = input.value;
            }
        });
    }
    if (port) { port.addEventListener('input', function () { portTouched = true; }); }
    if (edition && port) {
        edition.addEventListener('change', function () {
            const isBedrock = edition.value === 'bedrock';
            const suggested = isBedrock ? '19132' : '25565';
            if (!portTouched || port.value === '19132' || port.value === '25565') {
                port.value = suggested;
            }
        });
    }
})();
</script>
"""
    return render_page("Create Domain", content, script)


def render_world(token: str, error: str = "") -> str:
    content = f"""
<span class="badge">Step 2 of 2</span>
<h1>Minecraft World Creator</h1>
<p>Create a fresh world or import a Bedrock/Java world archive, then attach resource and behavior packs.</p>
{render_error(error)}

<div class="tabs" role="tablist" aria-label="World mode">
    <button type="button" class="tab active" id="tabCreate" data-mode="create" role="tab" aria-selected="true">Create World</button>
    <button type="button" class="tab" id="tabImport" data-mode="import" role="tab" aria-selected="false">Import World</button>
</div>

<form method="post" action="{esc(token_path('/create-world', token))}" enctype="multipart/form-data">
    <input type="hidden" name="mode" id="mode" value="create">
    <label>World Name
        <input name="world_name" type="text" required maxlength="80" value="World" placeholder="My World">
    </label>
    <div class="grid">
        <label>Gamemode
            <select name="gamemode">
                <option value="survival" selected>Survival</option>
                <option value="creative">Creative</option>
                <option value="adventure">Adventure</option>
            </select>
        </label>
        <label>Difficulty
            <select name="difficulty">
                <option value="peaceful">Peaceful</option>
                <option value="easy">Easy</option>
                <option value="normal" selected>Normal</option>
                <option value="hard">Hard</option>
            </select>
        </label>
    </div>
    <label>Seed <span class="label-note">(optional)</span>
        <input name="seed" type="text" maxlength="120" placeholder="Leave blank for random">
    </label>

    <section id="importSection" class="panel-section" hidden>
        <h2>Import World</h2>
        <label>World Archive <span class="label-note">(.zip or .mcworld)</span>
            <input name="world_file" id="worldFile" type="file" accept=".zip,.mcworld">
        </label>
        <p class="muted">The archive is safely extracted into <code>server/worlds/&lt;world_name&gt;</code>.</p>
    </section>

    <section class="panel-section" id="packsSection">
        <h2>Resource &amp; Behavior Packs</h2>
        <label>Resource Pack <span class="label-note">(.mcpack / .mcaddon / .zip)</span>
            <input name="resource_pack" type="file" accept=".mcpack,.mcaddon,.zip" multiple>
        </label>
        <label>Behavior Pack <span class="label-note">(.mcpack / .mcaddon / .zip)</span>
            <input name="behavior_pack" type="file" accept=".mcpack,.mcaddon,.zip" multiple>
        </label>
    </section>

    <button type="submit">Create World &amp; Host</button>
</form>
<p class="muted"><a href="{esc(token_path('/curseforge', token))}">Add a CurseForge mod, plugin, or file →</a></p>
"""
    script = r"""
<script>
(function () {
    const mode = document.getElementById('mode');
    const importSection = document.getElementById('importSection');
    const worldFile = document.getElementById('worldFile');
    const buttons = Array.prototype.slice.call(document.querySelectorAll('[data-mode]'));

    function setMode(value) {
        mode.value = value;
        importSection.hidden = value !== 'import';
        if (worldFile) { worldFile.required = value === 'import'; }
        buttons.forEach(function (button) {
            const active = button.getAttribute('data-mode') === value;
            button.classList.toggle('active', active);
            button.setAttribute('aria-selected', active ? 'true' : 'false');
        });
    }

    buttons.forEach(function (button) {
        button.addEventListener('click', function () { setMode(button.getAttribute('data-mode')); });
    });
    setMode('create');
})();
</script>
"""
    return render_page("Minecraft World Creator", content, script)


def render_curseforge(token: str, error: str = "", success: list[str] | None = None) -> str:
    success_block = ""
    if success:
        items = "\n".join(f"<li><code>{esc(item)}</code></li>" for item in success)
        success_block = f'<div class="success"><strong>Installed {len(success)} file(s).</strong><ul>{items}</ul></div>'

    key_file = BASE_DIR / ".curseforge_api_key"
    api_key_ready = bool(os.environ.get("CURSEFORGE_API_KEY") or os.environ.get("CF_API_KEY") or key_file.exists())
    key_note = (
        "CurseForge API key detected for project/file lookup."
        if api_key_ready
        else "Project lookup needs CURSEFORGE_API_KEY or .curseforge_api_key; direct permitted download links do not."
    )

    content = f"""
<span class="badge">CurseForge</span>
<h1>Add a Mod, Plugin, or File</h1>
<p>Paste a CurseForge project share link, a specific <code>/files/&lt;fileId&gt;</code> link, a project ID/slug, or a direct permitted download URL. Required CurseForge dependencies are installed recursively when API access permits.</p>
{render_error(error)}
{success_block}
<form method="post" action="{esc(token_path('/curseforge', token))}">
    <label>CurseForge Link
        <input name="url" type="text" required maxlength="2000" placeholder="https://www.curseforge.com/minecraft/...">
    </label>
    <div class="grid">
        <label>Destination
            <select name="destination">
                <option value="plugins" selected>Server plugins</option>
                <option value="mods">Mods (Fabric / Forge / NeoForge)</option>
                <option value="resource_packs">Resource packs</option>
                <option value="behavior_packs">Behavior packs</option>
                <option value="worlds">Worlds</option>
                <option value="datapacks">Data packs</option>
            </select>
        </label>
        <label>Specific File ID <span class="label-note">(optional)</span>
            <input name="file_id" type="number" min="1" placeholder="From /files/&lt;fileId&gt;">
        </label>
    </div>
    <label style="display:flex; flex-direction:row; align-items:center; gap:10px;">
        <input name="no_dependencies" type="checkbox" value="1" style="width:auto; min-height:auto;">
        <span>Install only this file; do not add required dependencies</span>
    </label>
    <button type="submit">Download &amp; Install</button>
</form>
<p class="muted">{esc(key_note)}</p>
<p class="muted">PaperMC cannot load ordinary Fabric/Forge mods as plugins; choose a compatible CurseForge Bukkit/Spigot/Paper plugin or a matching server loader. Files are downloaded only when CurseForge permits third-party API distribution; nothing is silently fetched from unrelated mirrors. Nothing downloaded is executed by this installer.</p>
<p><a href="{esc(token_path('/world-ui', token))}">← Back to World Creator</a></p>
"""
    return render_page("CurseForge Installer", content)


def render_confirmation() -> str:
    content = f"""
<span class="badge">Ready to host</span>
<h1>World Created &amp; Hosting Prepared</h1>
<div class="success">Your domain and world are configured; any selected resource and behavior packs have been added.</div>
<p>Return to your terminal and run <code>mchostserverown</code> again to start the Minecraft server and view live telemetry.</p>
"""
    return render_page("Ready to Host", content)


# ------------------------------- Form parsing ---------------------------------


def parse_urlencoded_form(body: bytes) -> tuple[dict[str, str], dict[str, list[tuple[str, bytes]]]]:
    fields: dict[str, str] = {}
    parsed = urllib.parse.parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True)
    for key, values in parsed.items():
        fields[key] = values[0] if values else ""
    return fields, {}


def parse_multipart_form(
    body: bytes, content_type: str
) -> tuple[dict[str, str], dict[str, list[tuple[str, bytes]]]]:
    """Parse multipart/form-data, preserving binary upload contents."""
    fields: dict[str, str] = {}
    files: dict[str, list[tuple[str, bytes]]] = {}

    raw_message = (
        b"Content-Type: "
        + content_type.encode("latin-1", errors="replace")
        + b"\r\nMIME-Version: 1.0\r\n\r\n"
        + body
    )
    message = BytesParser(policy=email_policy.default).parsebytes(raw_message)

    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue

        payload = part.get_payload(decode=True)
        if payload is None:
            raw_payload = part.get_payload()
            payload = raw_payload.encode("utf-8", errors="replace") if isinstance(raw_payload, str) else b""
            payload = payload or b""

        filename = part.get_filename()
        if filename is None:
            charset = part.get_content_charset() or "utf-8"
            fields[str(name)] = payload.decode(charset, errors="replace")
        elif filename:
            files.setdefault(str(name), []).append((filename, payload))

    return fields, files


def read_form_data(
    body: bytes, content_type: str
) -> tuple[dict[str, str], dict[str, list[tuple[str, bytes]]]]:
    content_type_lower = content_type.lower()
    if content_type_lower.startswith("multipart/form-data"):
        return parse_multipart_form(body, content_type)
    if content_type_lower.startswith("application/x-www-form-urlencoded") or not content_type:
        return parse_urlencoded_form(body)
    # JSON is not required, but accepting it for simple admin forms is harmless.
    if content_type_lower.startswith("application/json"):
        try:
            loaded = json.loads(body.decode("utf-8", errors="replace"))
            if isinstance(loaded, dict):
                return {str(k): "" if v is None else str(v) for k, v in loaded.items()}, {}
        except (ValueError, TypeError):
            return {}, {}
    return parse_urlencoded_form(body)


# ------------------------------- File safety ----------------------------------


def sanitize_filename(value: str, default: str = "upload") -> str:
    raw = value.replace("\\", "/").rsplit("/", 1)[-1]
    safe = re.sub(r"[^A-Za-z0-9._ -]+", "_", raw).strip(" .")
    return safe or default


def sanitize_world_name(value: str) -> str:
    name = value.strip() or "World"
    name = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).replace("/", "_").replace("\\", "_")
    name = name.strip(" .") or "World"
    if name in {".", ".."}:
        name = "World"
    return name[:80]


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for index in range(1, 1000):
        candidate = path.with_name(f"{path.stem}_{index}{path.suffix}")
        if not candidate.exists():
            return candidate
    raise ValueError(f"Could not find a free filename for {path.name}")


def save_pack_uploads(
    uploads: list[tuple[str, bytes]], destination: Path, allowed_extensions: tuple[str, ...]
) -> list[Path]:
    destination.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    for original_name, content in uploads:
        if not original_name:
            continue
        safe_name = sanitize_filename(original_name, "pack")
        extension = Path(safe_name).suffix.lower()
        if extension not in allowed_extensions:
            raise ValueError(
                f"Unsupported pack type '{extension or original_name}'. "
                f"Allowed: {', '.join(allowed_extensions)}"
            )
        if not content:
            raise ValueError(f"Uploaded pack '{original_name}' is empty.")

        target = unique_path(destination / safe_name)
        target.write_bytes(content)
        saved.append(target)

    return saved


def safe_extract_zip(content: bytes, destination: Path) -> None:
    """Extract a ZIP safely, rejecting traversal, absolute paths, and bad links."""
    destination.mkdir(parents=True, exist_ok=True)
    dest_root = os.path.realpath(destination)

    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise ValueError("The uploaded world is not a valid ZIP/.mcworld archive.") from exc

    with archive:
        for member in archive.infolist():
            member_name = member.filename
            if not member_name:
                continue

            normalized = member_name.replace("\\", "/")
            if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
                raise ValueError(f"Unsafe absolute path in world archive: {member_name}")
            parts = [part for part in normalized.split("/") if part not in ("", ".")]
            if any(part == ".." for part in parts):
                raise ValueError(f"Unsafe traversal path in world archive: {member_name}")
            if not parts:
                continue

            relative_name = "/".join(parts)
            target = os.path.realpath(os.path.join(dest_root, relative_name))
            if target != dest_root and not target.startswith(dest_root + os.sep):
                raise ValueError(f"Unsafe output path in world archive: {member_name}")

            # Never recreate symlinks or other special file types from untrusted ZIPs.
            mode = (member.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise ValueError(f"Symbolic links are not allowed in world archives: {member_name}")

            if member.is_dir():
                os.makedirs(target, exist_ok=True)
                continue

            parent = os.path.dirname(target)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with archive.open(member) as source, open(target, "wb") as output:
                shutil.copyfileobj(source, output)


# --------------------------- Minecraft properties -----------------------------


def property_value(value: object) -> str:
    return re.sub(r"[\r\n]+", " ", str(value)).strip()


def update_server_properties(updates: dict[str, str]) -> None:
    SERVER_DIR.mkdir(parents=True, exist_ok=True)
    clean_updates = {key: property_value(value) for key, value in updates.items()}

    existing = ""
    if SERVER_PROPERTIES_FILE.exists():
        existing = SERVER_PROPERTIES_FILE.read_text(encoding="utf-8", errors="replace")

    output: list[str] = []
    remaining = dict(clean_updates)

    for line in existing.splitlines():
        stripped = line.lstrip()
        if not stripped or stripped.startswith("#") or stripped.startswith("!") or "=" not in line:
            output.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in remaining:
            output.append(f"{key}={remaining.pop(key)}")
        else:
            output.append(line)

    for key, value in remaining.items():
        output.append(f"{key}={value}")

    SERVER_PROPERTIES_FILE.write_text("\n".join(output).rstrip("\n") + "\n", encoding="utf-8")


def read_json(path: Path, default: dict) -> dict:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else default
    except (OSError, ValueError, TypeError):
        return default


def process_create_world(
    fields: dict[str, str], files: dict[str, list[tuple[str, bytes]]]
) -> None:
    world_display_name = fields.get("world_name", "World").strip() or "World"
    world_name = sanitize_world_name(world_display_name)
    gamemode = fields.get("gamemode", "survival").strip().lower() or "survival"
    difficulty = fields.get("difficulty", "normal").strip().lower() or "normal"
    seed = fields.get("seed", "").strip()
    mode = fields.get("mode", "create").strip().lower() or "create"

    if gamemode not in ALLOWED_GAMEMODES:
        raise ValueError("Gamemode must be survival, creative, or adventure.")
    if difficulty not in ALLOWED_DIFFICULTIES:
        raise ValueError("Difficulty must be peaceful, easy, normal, or hard.")
    if mode not in ("create", "import"):
        raise ValueError("Mode must be Create World or Import World.")

    world_dir = WORLDS_DIR / world_name
    WORLDS_DIR.mkdir(parents=True, exist_ok=True)
    RESOURCE_PACKS_DIR.mkdir(parents=True, exist_ok=True)
    BEHAVIOR_PACKS_DIR.mkdir(parents=True, exist_ok=True)

    if world_dir.exists():
        raise ValueError(f"World '{world_name}' already exists. Choose another name.")

    world_dir_created = False
    saved_packs: list[Path] = []

    try:
        if mode == "import":
            world_uploads = files.get("world_file", []) + files.get("world_upload", [])
            if not world_uploads:
                raise ValueError("Import World requires a .zip or .mcworld upload.")
            original_name, world_content = world_uploads[0]
            extension = Path(original_name).suffix.lower()
            if extension not in WORLD_UPLOAD_EXTENSIONS:
                raise ValueError("Imported worlds must be .zip or .mcworld archives.")
            if not world_content:
                raise ValueError("The uploaded world archive is empty.")

            world_dir.mkdir(parents=True, exist_ok=False)
            world_dir_created = True
            safe_extract_zip(world_content, world_dir)
        else:
            world_dir.mkdir(parents=True, exist_ok=False)
            world_dir_created = True

        resource_uploads = files.get("resource_pack", []) + files.get("resource_packs", [])
        behavior_uploads = files.get("behavior_pack", []) + files.get("behavior_packs", [])

        saved_packs.extend(save_pack_uploads(resource_uploads, RESOURCE_PACKS_DIR, PACK_UPLOAD_EXTENSIONS))
        saved_packs.extend(save_pack_uploads(behavior_uploads, BEHAVIOR_PACKS_DIR, PACK_UPLOAD_EXTENSIONS))

        domain = read_json(DOMAIN_CONFIG_FILE, {})
        server_name = (
            str(domain.get("server_name") or domain.get("domain") or world_display_name)
            .replace("\r", " ")
            .replace("\n", " ")
        )
        ip = str(domain.get("ip") or domain.get("server_ip") or "127.0.0.1").strip()
        port = str(domain.get("port") or domain.get("server_port") or 19132).strip()
        edition = str(domain.get("edition") or "bedrock").strip().lower()

        updates = {
            "server-name": server_name,
            "motd": server_name,
            "domain": str(domain.get("domain") or server_name),
            "server-ip": ip,
            "server-port": port,
            "level-name": world_name,
            "world-name": world_name,
            "gamemode": gamemode,
            "difficulty": difficulty,
            "level-seed": seed,
        }
        if edition == "java":
            # PaperMC accepts a world path relative to the server directory.
            # Keep level-name simple first; users can adjust after first launch.
            updates["level-name"] = world_name

        update_server_properties(updates)

        HOST_READY_FILE.touch()
    except Exception:
        # Clean up only a directory this call created; never remove pre-existing data.
        if world_dir_created:
            shutil.rmtree(world_dir, ignore_errors=True)
        for pack in saved_packs:
            try:
                pack.unlink(missing_ok=True)
            except OSError:
                pass
        raise


# ------------------------------- Authentication -------------------------------


def read_admin_credentials() -> tuple[str, str] | None:
    try:
        first_line = ADMIN_CREDS_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[0]
    except (OSError, IndexError):
        return None
    username, separator, password = first_line.partition(":")
    if not separator:
        return None
    return username, password


def write_admin_credentials(username: str, password: str) -> None:
    # Requirement format is username:password. Colons cannot occur in username.
    ADMIN_CREDS_FILE.write_text(f"{username}:{password}\n", encoding="utf-8")
    try:
        os.chmod(ADMIN_CREDS_FILE, 0o600)
    except OSError:
        pass


# --------------------------------- HTTP UI ------------------------------------


class ReusableThreadingHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class PanelHandler(BaseHTTPRequestHandler):
    server_version = "mc-instant-host"
    protocol_version = "HTTP/1.1"

    def respond_html(self, content: str, status: int = 200) -> None:
        body = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
            "img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, path: str) -> None:
        location = token_path(path, RUN_TOKEN)
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def query_token(self) -> str:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        return query.get("token", [""])[0]

    def respond_forbidden(self) -> None:
        self.respond_html(render_page("Forbidden", "<h1>Forbidden</h1><p>Missing or invalid access token.</p>"), 403)

    def respond_not_found(self) -> None:
        self.respond_html(render_page("Not Found", "<h1>Not Found</h1><p>The requested page does not exist.</p>"), 404)

    def respond_error_page(self, token: str, error: str, page: str = "world") -> None:
        if page == "login":
            self.respond_html(render_login(token, error), 400)
        elif page == "domain":
            self.respond_html(render_domain(token, error), 400)
        else:
            self.respond_html(render_world(token, error), 400)

    def read_posted_form(self) -> tuple[dict[str, str], dict[str, list[tuple[str, bytes]]]]:
        raw_length = self.headers.get("Content-Length", "0") or "0"
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length.") from exc
        if length < 0:
            raise ValueError("Invalid Content-Length.")
        body = self.rfile.read(length) if length else b""
        content_type = self.headers.get("Content-Type", "")
        return read_form_data(body, content_type)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        token = query.get("token", [""])[0]
        if token != RUN_TOKEN:
            self.respond_forbidden()
            return

        path = parsed.path
        if path in ("/", "/login"):
            self.respond_html(render_login(RUN_TOKEN))
            return

        if path == "/domain":
            if not SESSION_ACTIVE_FILE.exists():
                self.redirect("/")
                return
            self.respond_html(render_domain(RUN_TOKEN))
            return

        if path in ("/world-ui", "/world", "/world-creator"):
            if not SESSION_ACTIVE_FILE.exists():
                self.redirect("/")
                return
            if not DOMAIN_CONFIG_FILE.exists():
                self.redirect("/domain")
                return
            self.respond_html(render_world(RUN_TOKEN))
            return

        if path == "/curseforge":
            if not SESSION_ACTIVE_FILE.exists():
                self.redirect("/")
                return
            self.respond_html(render_curseforge(RUN_TOKEN))
            return

        if path == "/confirmation":
            self.respond_html(render_confirmation())
            return

        self.respond_not_found()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        fields: dict[str, str] = {}
        files: dict[str, list[tuple[str, bytes]]] = {}
        try:
            fields, files = self.read_posted_form()
        except (ValueError, OSError) as exc:
            token = query.get("token", [""])[0] or fields.get("token", "")
            if token != RUN_TOKEN:
                self.respond_forbidden()
                return
            page = "login" if path == "/login" else "domain" if path == "/domain" else "world"
            self.respond_error_page(RUN_TOKEN, str(exc), page)
            return

        token = query.get("token", [""])[0] or fields.get("token", "")
        if token != RUN_TOKEN:
            self.respond_forbidden()
            return

        if path == "/login":
            self.handle_login(fields)
            return
        if path == "/domain":
            self.handle_domain(fields)
            return
        if path == "/create-world":
            self.handle_create_world(fields, files)
            return
        if path == "/curseforge":
            self.handle_curseforge(fields)
            return

        self.respond_not_found()

    def handle_login(self, fields: dict[str, str]) -> None:
        username = fields.get("username", "").strip()
        password = fields.get("password", "")

        if not username or not password:
            self.respond_html(render_login(RUN_TOKEN, "Username and password are required."), 400)
            return
        if ":" in username or "\n" in username or "\r" in username:
            self.respond_html(render_login(RUN_TOKEN, "Username cannot contain ':' or newlines."), 400)
            return

        if ADMIN_CREDS_FILE.exists():
            expected = read_admin_credentials()
            if expected is None or (username, password) != expected:
                self.respond_html(render_login(RUN_TOKEN, "Invalid username or password."), 403)
                return
        else:
            try:
                write_admin_credentials(username, password)
            except OSError as exc:
                self.respond_html(render_login(RUN_TOKEN, f"Could not save administrator credentials: {exc}"), 500)
                return

        SESSION_ACTIVE_FILE.touch()
        self.redirect("/domain")

    def handle_domain(self, fields: dict[str, str]) -> None:
        if not SESSION_ACTIVE_FILE.exists():
            self.redirect("/")
            return

        server_name = fields.get("server_name", "").strip() or fields.get("domain", "").strip()
        if not server_name:
            self.respond_html(render_domain(RUN_TOKEN, "Domain / Server Name is required."), 400)
            return

        edition = fields.get("edition", "bedrock").strip().lower() or "bedrock"
        if edition not in ALLOWED_EDITIONS:
            self.respond_html(render_domain(RUN_TOKEN, "Edition must be bedrock or java."), 400)
            return

        default_port = 19132 if edition == "bedrock" else 25565
        port_raw = fields.get("port", "").strip() or str(default_port)
        try:
            port = int(port_raw)
        except ValueError:
            self.respond_html(render_domain(RUN_TOKEN, "Port must be a number from 1 to 65535."), 400)
            return
        if port < 1 or port > 65535:
            self.respond_html(render_domain(RUN_TOKEN, "Port must be a number from 1 to 65535."), 400)
            return

        ip_choice = fields.get("ip_choice", "").strip()
        ip = fields.get("ip", "").strip() or ip_choice or "127.0.0.1"
        ip = ip.strip()
        if "\n" in ip or "\r" in ip:
            self.respond_html(render_domain(RUN_TOKEN, "IP address cannot contain newlines."), 400)
            return

        domain_config = {
            "domain": server_name,
            "server_name": server_name,
            "ip": ip,
            "port": port,
            "edition": edition,
            "server_ip": ip,
            "server_port": port,
        }

        try:
            DOMAIN_CONFIG_FILE.write_text(json.dumps(domain_config, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            self.respond_html(render_domain(RUN_TOKEN, f"Could not save domain configuration: {exc}"), 500)
            return

        self.redirect("/world-ui")

    def handle_curseforge(self, fields: dict[str, str]) -> None:
        if not SESSION_ACTIVE_FILE.exists():
            self.redirect("/")
            return

        from curseforge_install import CurseForgeError, install_curseforge

        share_link = fields.get("url", "").strip() or fields.get("link", "").strip()
        destination = fields.get("destination", "plugins").strip() or "plugins"
        file_id_raw = fields.get("file_id", "").strip()
        file_id: int | None = None

        if not share_link:
            self.respond_html(render_curseforge(RUN_TOKEN, "A CurseForge link is required."), 400)
            return
        if file_id_raw:
            try:
                file_id = int(file_id_raw)
                if file_id < 1:
                    raise ValueError
            except ValueError:
                self.respond_html(render_curseforge(RUN_TOKEN, "File ID must be a positive integer."), 400)
                return

        try:
            created = install_curseforge(
                share_link,
                destination,
                file_id=file_id,
                recursive_dependencies=fields.get("no_dependencies", "") != "1",
            )
        except (CurseForgeError, ValueError, OSError) as exc:
            self.respond_html(render_curseforge(RUN_TOKEN, str(exc)), 400)
            return
        except Exception as exc:
            self.respond_html(render_curseforge(RUN_TOKEN, f"Could not install CurseForge file: {exc}"), 500)
            return

        self.respond_html(render_curseforge(RUN_TOKEN, success=[str(path) for path in created]))

    def handle_create_world(
        self, fields: dict[str, str], files: dict[str, list[tuple[str, bytes]]]
    ) -> None:
        if not SESSION_ACTIVE_FILE.exists():
            self.redirect("/")
            return
        if not DOMAIN_CONFIG_FILE.exists():
            self.redirect("/domain")
            return

        try:
            process_create_world(fields, files)
        except (ValueError, OSError, zipfile.BadZipFile) as exc:
            self.respond_html(render_world(RUN_TOKEN, str(exc)), 400)
            return
        except Exception as exc:  # Keep the local panel responsive on bad uploads.
            self.respond_html(render_world(RUN_TOKEN, f"Could not create world: {exc}"), 500)
            return

        self.respond_html(render_confirmation())
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def log_message(self, format: str, *args: object) -> None:
        # Keep the terminal ready for the live dashboard; errors remain in responses.
        return


def attempt_open_url(url: str) -> None:
    opener = shutil.which("termux-open-url") or shutil.which("xdg-open")
    if not opener:
        return

    def open_in_background() -> None:
        try:
            subprocess.Popen(
                [opener, url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
        except Exception:
            return

    threading.Thread(target=open_in_background, daemon=True).start()


def main() -> None:
    SERVER_DIR.mkdir(parents=True, exist_ok=True)
    WORLDS_DIR.mkdir(parents=True, exist_ok=True)
    RESOURCE_PACKS_DIR.mkdir(parents=True, exist_ok=True)
    BEHAVIOR_PACKS_DIR.mkdir(parents=True, exist_ok=True)

    url = f"http://{HOST}:{PORT}/?token={token_query(RUN_TOKEN)}"
    print(url, flush=True)

    with ReusableThreadingHTTPServer((HOST, PORT), PanelHandler) as httpd:
        attempt_open_url(url)
        try:
            httpd.serve_forever(poll_interval=0.5)
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()


if __name__ == "__main__":
    main()
