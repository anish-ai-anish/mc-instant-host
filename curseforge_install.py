#!/usr/bin/env python3
"""Install CurseForge Minecraft mods/plugins/files using only the Python standard library."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from control_panel import sanitize_filename, unique_path

BASE_DIR = Path(__file__).resolve().parent
SERVER_DIR = BASE_DIR / "server"
API_BASE = os.environ.get("CURSEFORGE_API_BASE", "https://api.curseforge.com/v1").rstrip("/")
MINECRAFT_GAME_ID = int(os.environ.get("CURSEFORGE_GAME_ID", "432"))
MINECRAFT_VERSION = os.environ.get("MCHOST_MINECRAFT_VERSION", "1.21.4")
USER_AGENT = "mc-instant-host/1.1 (CurseForge installer)"

# relationType 3 = RequiredDependency in CurseForge's FileRelationType.
REQUIRED_DEPENDENCY = 3

DESTINATIONS: dict[str, Path] = {
    "plugins": SERVER_DIR / "plugins",
    "mods": SERVER_DIR / "mods",
    "resource_packs": SERVER_DIR / "resource_packs",
    "behavior_packs": SERVER_DIR / "behavior_packs",
    "worlds": SERVER_DIR / "worlds",
    "datapacks": SERVER_DIR / "worlds" / "world" / "datapacks",  # adjusted per world if desired
}

DESTINATION_ALIASES = {
    "plugin": "plugins",
    "bukkit-plugins": "plugins",
    "server-plugins": "plugins",
    "mod": "mods",
    "mc-mods": "mods",
    "resource-packs": "resource_packs",
    "resourcepack": "resource_packs",
    "resource_pack": "resource_packs",
    "behavior-packs": "behavior_packs",
    "behaviour_packs": "behavior_packs",
    "behaviour-packs": "behavior_packs",
    "world": "worlds",
    "maps": "worlds",
    "data-packs": "datapacks",
}

PROJECT_TYPE_DESTINATIONS = {
    "bukkit-plugins": "plugins",
    "plugins": "plugins",
    "mc-mods": "mods",
    "mods": "mods",
    "resource-packs": "resource_packs",
    "data-packs": "datapacks",
    "worlds": "worlds",
    "mc-worlds": "worlds",
    "maps": "worlds",
    "mc-addons": "behavior_packs",
    "addons": "behavior_packs",
}


class CurseForgeError(RuntimeError):
    """A clear, user-actionable CurseForge installation error."""


@dataclass
class CurseForgeReference:
    project_id: int | None = None
    file_id: int | None = None
    slug: str | None = None
    project_type: str | None = None
    direct_url: str | None = None
    original: str = ""


def normalize_destination(value: str | None, inferred: str | None = None) -> str:
    destination = (value or inferred or "plugins").strip().lower().replace(" ", "_")
    destination = DESTINATION_ALIASES.get(destination, destination)
    if destination not in DESTINATIONS:
        allowed = ", ".join(sorted(DESTINATIONS))
        raise CurseForgeError(f"Unknown destination '{value}'. Choose one of: {allowed}.")
    return destination


def destination_dir(destination: str) -> Path:
    normalized = normalize_destination(destination)
    path = DESTINATIONS[normalized]
    path.mkdir(parents=True, exist_ok=True)
    return path


def is_curseforge_host(host: str) -> bool:
    host = host.lower().split(":", 1)[0]
    if host.startswith("www."):
        host = host[4:]
    return host == "curseforge.com" or host.endswith(".curseforge.com")


def parse_curseforge_reference(value: str) -> CurseForgeReference:
    """Parse CurseForge project/file URLs, numeric project IDs, slugs, or direct links."""
    value = value.strip()
    if not value:
        raise CurseForgeError("A CurseForge project/file share link is required.")

    if value.isdigit():
        return CurseForgeReference(project_id=int(value), original=value)

    # A bare slug is accepted in addition to a full share link.
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{1,99}", value) and "://" not in value:
        return CurseForgeReference(slug=value.lower(), original=value)

    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise CurseForgeError("Paste an http(s) CurseForge share link, project ID, slug, or direct download URL.")

    if not is_curseforge_host(parsed.netloc):
        # CurseForge CDN and other author-provided direct file links need no API lookup.
        return CurseForgeReference(direct_url=value, original=value)

    parts = [urllib.parse.unquote(part) for part in parsed.path.split("/") if part]
    reference = CurseForgeReference(original=value)

    # https://www.curseforge.com/projects/123456[/files/123...]
    if parts and parts[0].lower() == "projects" and len(parts) > 1 and parts[1].isdigit():
        reference.project_id = int(parts[1])
        rest = parts[2:]
        if rest:
            _parse_file_suffix(reference, rest)
        return reference

    # https://www.curseforge.com/minecraft/mc-mods/slug[/files/123...]
    if len(parts) >= 3 and parts[0].lower() == "minecraft":
        reference.project_type = parts[1].lower()
        reference.slug = parts[2].lower()
        rest = parts[3:]
        if rest:
            _parse_file_suffix(reference, rest)
        return reference

    # Legacy /api/v1/mods/123 or /api/projects/123 links.
    lowered = [part.lower() for part in parts]
    for marker in ("mods", "projects", "mc-mods"):
        if marker in lowered:
            index = lowered.index(marker)
            if len(parts) > index + 1 and parts[index + 1].isdigit():
                reference.project_id = int(parts[index + 1])
                if len(parts) > index + 3 and parts[index + 2].lower() == "files" and parts[index + 3].isdigit():
                    reference.file_id = int(parts[index + 3])
                return reference

    raise CurseForgeError(
        "Could not recognize that CurseForge link. Expected /minecraft/<type>/<slug>[/files/<fileId>] "
        "or /projects/<projectId>, or a direct download URL."
    )


def _parse_file_suffix(reference: CurseForgeReference, rest: list[str]) -> None:
    if not rest:
        return
    marker = rest[0].lower()
    if marker in ("files", "download") and len(rest) > 1 and rest[1].isdigit():
        reference.file_id = int(rest[1])
    elif marker == "files" and len(rest) > 1:
        # Some share links use /files/<fileId>/download or /files/all; only numeric IDs are pinnable.
        return
    if marker == "download" and len(rest) > 1 and rest[1].isdigit():
        reference.file_id = int(rest[1])
    # /files/<fileId>/download and /files/<fileId>/filename are already handled above.


def api_key() -> str:
    key = os.environ.get("CURSEFORGE_API_KEY", "").strip() or os.environ.get("CF_API_KEY", "").strip()
    if key:
        return key

    key_file = BASE_DIR / ".curseforge_api_key"
    if key_file.is_file():
        try:
            key = key_file.read_text(encoding="utf-8").strip().splitlines()[0].strip()
        except (OSError, IndexError):
            key = ""
        if key:
            return key

    raise CurseForgeError(
        "CurseForge requires an API key for project/file lookup. Set CURSEFORGE_API_KEY, "
        "or write your key to .curseforge_api_key with chmod 600. You can create a key at "
        "https://console.curseforge.com/. Direct download URLs do not need an API key."
    )


def api_get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    query = urllib.parse.urlencode(params or {})
    url = API_BASE + path + (f"?{query}" if query else "")
    request = urllib.request.Request(
        url,
        headers={
            "x-api-key": api_key(),
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            pass
        raise CurseForgeError(
            f"CurseForge API returned HTTP {exc.code} for {path}." + (f" {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise CurseForgeError(f"Could not reach CurseForge API: {exc.reason}") from exc

    try:
        loaded = json.loads(raw.decode("utf-8", errors="replace"))
    except (ValueError, UnicodeError) as exc:
        raise CurseForgeError("CurseForge API returned invalid JSON.") from exc
    if not isinstance(loaded, dict):
        raise CurseForgeError("CurseForge API returned an unexpected response.")
    return loaded


def api_data(path: str, params: dict[str, Any] | None = None) -> Any:
    response = api_get(path, params)
    return response.get("data")


def find_project_id(reference: CurseForgeReference) -> int:
    if reference.project_id is not None:
        return reference.project_id
    if not reference.slug:
        raise CurseForgeError("No CurseForge project ID or slug was found in the link.")

    slug = reference.slug.lower()
    # CurseForge supports slug filtering; retain a broader search fallback for API versions.
    searches = [
        {"gameId": MINECRAFT_GAME_ID, "slug": slug, "pageSize": 10},
        {"gameId": MINECRAFT_GAME_ID, "searchFilter": slug, "pageSize": 25},
    ]
    for params in searches:
        data = api_data("/mods/search", params) or []
        if not isinstance(data, list):
            continue
        for item in data:
            if not isinstance(item, dict):
                continue
            if str(item.get("slug", "")).lower() == slug and item.get("id") is not None:
                return int(item["id"])
        if data and isinstance(data[0], dict) and data[0].get("id") is not None:
            # Only fall back to first result for exact slug searches, not broad searchFilter results.
            if "slug" in params:
                return int(data[0]["id"])

    raise CurseForgeError(f"Could not find CurseForge project '{reference.slug}'.")


def _available_files(project_id: int, requested_file_id: int | None) -> list[dict[str, Any]]:
    if requested_file_id is not None:
        file_data = api_data(f"/mods/{project_id}/files/{requested_file_id}")
        if not isinstance(file_data, dict):
            raise CurseForgeError(f"CurseForge file {requested_file_id} was not found.")
        return [file_data]

    data = api_data(f"/mods/{project_id}/files", {"pageSize": 50}) or []
    if not isinstance(data, list):
        raise CurseForgeError("CurseForge returned an unexpected file list.")
    return [item for item in data if isinstance(item, dict)]


def choose_file(files: list[dict[str, Any]], requested_file_id: int | None = None) -> dict[str, Any]:
    if not files:
        raise CurseForgeError("This CurseForge project has no downloadable files returned by the API.")

    if requested_file_id is not None:
        for file_data in files:
            if int(file_data.get("id") or -1) == requested_file_id:
                return file_data
        # _available_files already queried the exact endpoint; use its result if present.
        return files[0]

    available = [f for f in files if f.get("isAvailable", True)]
    if not available:
        available = files

    releases = [f for f in available if int(f.get("releaseType") or 0) == 1]
    pool = releases or available

    # Prefer files that explicitly match this server's Minecraft version, then API order.
    version_match = [f for f in pool if MINECRAFT_VERSION in [str(v) for v in (f.get("gameVersions") or [])]]
    return (version_match or pool)[0]


def get_download_url(project_id: int, file_data: dict[str, Any]) -> str:
    download_url = str(file_data.get("downloadUrl") or "").strip()
    if download_url:
        return download_url

    file_id_raw = file_data.get("id") or file_data.get("fileId")
    if not file_id_raw:
        raise CurseForgeError("CurseForge did not return a file ID or download URL.")
    file_id = int(file_id_raw)

    # CurseForge can return downloadUrl=null; ask the dedicated endpoint when permitted.
    try:
        resolved = api_data(f"/mods/{project_id}/files/{file_id}/download-url")
    except CurseForgeError as exc:
        raise CurseForgeError(
            "CurseForge did not provide a download URL. The author may disallow third-party API downloads, "
            "or the file may require manual download from CurseForge. Paste a direct permitted CDN link instead. "
            f"Details: {exc}"
        ) from exc

    if isinstance(resolved, str) and resolved.strip():
        return resolved.strip()
    if isinstance(resolved, dict):
        for key in ("downloadUrl", "url", "downloadURL"):
            if resolved.get(key):
                return str(resolved[key]).strip()

    raise CurseForgeError(
        "CurseForge returned downloadUrl=null. The project author may disallow third-party API distribution, "
        "or no server-compatible file is available. Use a direct permitted download link or download manually."
    )


def sha_digest(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_checksums(path: Path, hashes: list[dict[str, Any]] | None) -> None:
    """Verify SHA-1/MD5/SHA-256 when CurseForge supplies a known hash."""
    if not hashes:
        return

    for item in hashes:
        if not isinstance(item, dict) or not item.get("value"):
            continue
        algorithm_name = str(item.get("algorithm") or item.get("algo") or item.get("type") or "").lower()
        value = str(item["value"]).strip().lower()
        if algorithm_name in ("sha1", "sha-1", "1"):
            algorithm = "sha1"
        elif algorithm_name in ("md5", "2"):
            algorithm = "md5"
        elif algorithm_name in ("sha256", "sha-256", "3"):
            algorithm = "sha256"
        else:
            continue

        actual = sha_digest(path, algorithm).lower()
        if actual != value:
            raise CurseForgeError(
                f"Checksum mismatch for {path.name}: expected {algorithm} {value}, got {actual}."
            )
        return


def safe_download_name(value: str, fallback: str) -> str:
    name = sanitize_filename(value, fallback)
    return name or fallback


def download_to_new_file(url: str, destination_dir_path: Path, filename: str) -> Path:
    if not urllib.parse.urlsplit(url).scheme in ("http", "https"):
        raise CurseForgeError("Download URL must use http or https.")

    destination_dir_path.mkdir(parents=True, exist_ok=True)
    safe_name = safe_download_name(filename, "download")
    target = unique_path(destination_dir_path / safe_name)
    temporary = target.with_name(f".{target.name}.{os.getpid()}.part")

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response, temporary.open("wb") as output:
            shutil_copy(response, output)
    except urllib.error.HTTPError as exc:
        temporary.unlink(missing_ok=True)
        raise CurseForgeError(f"Download failed with HTTP {exc.code}: {url}") from exc
    except urllib.error.URLError as exc:
        temporary.unlink(missing_ok=True)
        raise CurseForgeError(f"Download failed: {exc.reason}") from exc
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    # Never replace a file created by another process or user.
    if target.exists():
        temporary.unlink(missing_ok=True)
        target = unique_path(destination_dir_path / safe_name)
        raise CurseForgeError(f"Target appeared during download; retry. Refusing to overwrite {target}.")
    os.replace(temporary, target)
    return target


def shutil_copy(source: Any, output: Any) -> None:
    while True:
        chunk = source.read(1024 * 1024)
        if not chunk:
            break
        output.write(chunk)


def direct_filename(url: str, fallback: str = "download") -> str:
    parsed = urllib.parse.urlsplit(url)
    name = Path(urllib.parse.unquote(parsed.path)).name
    return safe_download_name(name, fallback)


def install_curseforge(
    share_link: str,
    destination: str = "plugins",
    file_id: int | None = None,
    recursive_dependencies: bool = True,
) -> list[Path]:
    """Install one CurseForge file plus required dependencies into server/. Returns created files."""
    reference = parse_curseforge_reference(share_link)
    inferred_destination = PROJECT_TYPE_DESTINATIONS.get(reference.project_type or "")
    normalized_destination = normalize_destination(destination or inferred_destination or "plugins")
    output_dir = destination_dir(normalized_destination)

    # Direct CDN/download URLs can work without CurseForge API access.
    if reference.direct_url:
        # If no API key exists, don't block an author-provided direct download.
        name = direct_filename(reference.direct_url, "download")
        created = download_to_new_file(reference.direct_url, output_dir, name)
        return [created]

    project_id = find_project_id(reference)
    requested_file_id = file_id or reference.file_id
    files = _available_files(project_id, requested_file_id)
    root_file = choose_file(files, requested_file_id)
    created_files: list[Path] = []
    visited: set[tuple[int, int, str]] = set()

    def install_project(
        current_project_id: int,
        current_file_id: int | None,
        file_data_hint: dict[str, Any] | None,
        output_path: Path,
    ) -> None:
        available = [file_data_hint] if file_data_hint is not None else []
        if current_file_id is not None and not available:
            available = _available_files(current_project_id, current_file_id)
        elif not available:
            available = _available_files(current_project_id, None)

        selected = choose_file([f for f in available if isinstance(f, dict)], current_file_id)
        selected_file_id_raw = selected.get("id") or selected.get("fileId") or current_file_id
        selected_file_id = int(selected_file_id_raw) if selected_file_id_raw is not None else -1

        visit_key = (current_project_id, selected_file_id, output_path.name)
        if visit_key in visited:
            return
        visited.add(visit_key)

        download_url = get_download_url(current_project_id, selected)
        filename = str(
            selected.get("fileName")
            or selected.get("name")
            or direct_filename(download_url, f"file-{selected_file_id}")
        )
        created = download_to_new_file(download_url, output_path, filename)

        # Check checksums supplied by CurseForge before reporting success.
        hashes = selected.get("hashes") if isinstance(selected.get("hashes"), list) else []
        try:
            verify_checksums(created, hashes)
        except Exception:
            created.unlink(missing_ok=True)
            raise
        created_files.append(created)

        if not recursive_dependencies:
            return

        dependencies = selected.get("dependencies") or selected.get("dependency") or []
        if not isinstance(dependencies, list):
            return
        for dependency in dependencies:
            if not isinstance(dependency, dict):
                continue
            relation_type = int(dependency.get("relationType") or dependency.get("relation") or 0)
            if relation_type != REQUIRED_DEPENDENCY:
                continue
            dependency_project_id_raw = (
                dependency.get("modId")
                or dependency.get("projectId")
                or dependency.get("projectID")
                or dependency.get("id")
            )
            if dependency_project_id_raw is None:
                continue
            dependency_project_id = int(dependency_project_id_raw)
            dependency_file_id_raw = dependency.get("fileId") or dependency.get("fileID")
            dependency_file_id = int(dependency_file_id_raw) if dependency_file_id_raw else None
            install_project(dependency_project_id, dependency_file_id, None, output_path)

    install_project(project_id, requested_file_id, root_file, output_dir)
    return created_files


def print_usage() -> int:
    print(
        "CurseForge installer:\n"
        "  mchostserverown curseforge <curseforge-link> [destination] [--file-id N] [--no-dependencies]\n"
        "\nDestinations: plugins, mods, resource_packs, behavior_packs, worlds, datapacks\n"
        "\nExamples:\n"
        "  mchostserverown curseforge https://www.curseforge.com/minecraft/bukkit-plugins/essentialsx plugins\n"
        "  mchostserverown curseforge https://www.curseforge.com/minecraft/mc-mods/sodium/files/1234567 mods --file-id 1234567\n"
        "\nProject lookup requires CURSEFORGE_API_KEY (or .curseforge_api_key). "
        "Direct permitted download URLs need no key. CurseForge authors can disallow third-party API downloads."
    )
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="mchostserverown curseforge", description="Install CurseForge mods/plugins/files.")
    parser.add_argument("link", nargs="?", help="CurseForge project/file share link, project ID, slug, or direct download URL")
    parser.add_argument("destination", nargs="?", default="plugins", help="Install folder: plugins, mods, resource_packs, behavior_packs, worlds")
    parser.add_argument("--file-id", type=int, default=None, help="Pin an exact CurseForge file ID")
    parser.add_argument("--no-dependencies", action="store_true", help="Do not recursively install required CurseForge dependencies")
    parser.add_argument("--help-full", action="store_true")
    args = parser.parse_args(argv)

    if args.help_full or not args.link:
        return print_usage()

    try:
        created = install_curseforge(
            args.link,
            args.destination,
            args.file_id,
            recursive_dependencies=not args.no_dependencies,
        )
    except (CurseForgeError, ValueError, OSError) as exc:
        print(f"curseforge-install: {exc}", file=sys.stderr)
        return 1

    print(f"Installed {len(created)} file(s).")
    for path in created:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
