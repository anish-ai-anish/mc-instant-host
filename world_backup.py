#!/usr/bin/env python3
"""Safe world backups for mc-instant-host (standard library only)."""

from __future__ import annotations

import os
import re
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from control_panel import safe_extract_zip, sanitize_world_name

BASE_DIR = Path(__file__).resolve().parent
SERVER_DIR = BASE_DIR / "server"
WORLDS_DIR = SERVER_DIR / "worlds"
BACKUP_DIR = BASE_DIR / "backups"


def print_error(message: str) -> int:
    print(f"mc-backup: {message}", file=sys.stderr)
    return 1


def find_world_dir(world_name: str) -> Path:
    safe_name = sanitize_world_name(world_name)
    world_dir = WORLDS_DIR / safe_name
    if not world_dir.is_dir():
        raise ValueError(f"World '{safe_name}' was not found in {WORLDS_DIR}.")
    return world_dir


def list_world_dirs() -> list[Path]:
    if not WORLDS_DIR.is_dir():
        return []
    return sorted((path for path in WORLDS_DIR.iterdir() if path.is_dir()), key=lambda p: p.name.lower())


def backup_name(label: str) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe_label = re.sub(r"[^A-Za-z0-9._ -]+", "_", label).strip(" .") or "world"
    base = BACKUP_DIR / f"{safe_label}-{timestamp}.zip"
    if not base.exists():
        return base
    for index in range(1, 1000):
        candidate = BACKUP_DIR / f"{safe_label}-{timestamp}-{index}.zip"
        if not candidate.exists():
            return candidate
    raise ValueError("Could not find an unused backup filename.")


def add_world_to_zip(archive: zipfile.ZipFile, world_dir: Path, prefix: str = "") -> int:
    file_count = 0
    for path in sorted(world_dir.rglob("*")):
        if path.is_symlink():
            continue
        if not path.is_file():
            continue
        relative = path.relative_to(world_dir).as_posix()
        arcname = f"{prefix}{relative}" if prefix else relative
        archive.write(path, arcname)
        file_count += 1
    return file_count


def make_backup(world_name: str = "") -> Path:
    if world_name:
        world_dirs = [find_world_dir(world_name)]
        archive_path = backup_name(world_dirs[0].name)
    else:
        world_dirs = list_world_dirs()
        if not world_dirs:
            raise ValueError(f"No worlds found in {WORLDS_DIR}.")
        archive_path = backup_name("worlds-all")

    temporary_path = archive_path.with_suffix(".tmp")
    total_files = 0
    try:
        with zipfile.ZipFile(temporary_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            if world_name:
                total_files += add_world_to_zip(archive, world_dirs[0])
            else:
                for world_dir in world_dirs:
                    total_files += add_world_to_zip(archive, world_dir, prefix=f"{world_dir.name}/")
        os.replace(temporary_path, archive_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise

    print(f"Backed up {len(world_dirs)} world(s), {total_files} file(s).")
    print(archive_path)
    return archive_path


def list_backups() -> int:
    if not BACKUP_DIR.is_dir():
        print("No backups found.")
        return 0

    backups = sorted(BACKUP_DIR.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not backups:
        print("No backups found.")
        return 0

    for backup in backups:
        size_kb = max(1, (backup.stat().st_size + 1023) // 1024)
        modified = datetime.fromtimestamp(backup.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        print(f"{backup}  {size_kb} KB  {modified}")
    return 0


def restore_backup(archive_name: str, new_world_name: str) -> Path:
    if not archive_name:
        raise ValueError("Usage: mchostserverown restore <backup.zip> <new_world_name>")
    if not new_world_name:
        raise ValueError("Restore requires a new world name; existing worlds are never overwritten.")

    archive_path = Path(archive_name).expanduser()
    if not archive_path.is_absolute():
        cwd_candidate = Path.cwd() / archive_path
        repo_candidate = BASE_DIR / archive_path
        backup_candidate = BACKUP_DIR / archive_path
        if cwd_candidate.exists():
            archive_path = cwd_candidate
        elif repo_candidate.exists():
            archive_path = repo_candidate
        elif backup_candidate.exists():
            archive_path = backup_candidate
    archive_path = archive_path.resolve()

    if not archive_path.is_file():
        raise ValueError(f"Backup archive not found: {archive_name}")
    if archive_path.suffix.lower() not in (".zip", ".mcworld"):
        raise ValueError("Backup restore expects a ZIP/.mcworld archive.")

    world_name = sanitize_world_name(new_world_name)
    WORLDS_DIR.mkdir(parents=True, exist_ok=True)
    target_dir = WORLDS_DIR / world_name
    if target_dir.exists():
        raise ValueError(f"Refusing to overwrite existing world: {target_dir}")

    target_dir.mkdir(parents=True, exist_ok=False)
    target_created = True
    try:
        safe_extract_zip(archive_path.read_bytes(), target_dir)
    except Exception:
        if target_created:
            shutil.rmtree(target_dir, ignore_errors=True)
        raise

    print(f"Restored backup into new world '{world_name}'.")
    print(target_dir)
    print("Set level-name in server/server.properties if you want Minecraft to launch this restored world.")
    return target_dir


def print_usage() -> int:
    print(
        "World backups:\n"
        "  mchostserverown backup [world_name]       Create a timestamped ZIP snapshot\n"
        "  mchostserverown backups                  List saved backups\n"
        "  mchostserverown restore <zip> <new_name> Restore into a NEW world (never overwrite)\n"
        "\nBackups are stored in backups/. Stop the server or make a server-side flush before backing up live worlds."
    )
    return 0


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        return print_usage()

    command = argv[0].lower()
    try:
        if command in ("backup", "create"):
            make_backup(argv[1] if len(argv) > 1 else "")
            return 0
        if command in ("backups", "list", "list-backups"):
            return list_backups()
        if command == "restore":
            restore_backup(argv[1] if len(argv) > 1 else "", argv[2] if len(argv) > 2 else "")
            return 0
        return print_error(f"Unknown command '{command}'. Run 'mchostserverown restore' for usage, or use backup/backups/restore.")
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        return print_error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
