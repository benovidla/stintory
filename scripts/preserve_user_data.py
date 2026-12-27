"""Fail-closed, non-destructive upgrade preflight for Stintory source installers.

History lives OUTSIDE the installation folder. Before changing any launcher or
installing dependencies, snapshot the existing data tree and verify byte-for-byte.
Never delete, migrate, merge, repair or replace the user's original history here.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import uuid


class DataSafetyError(RuntimeError):
    pass


def data_location(platform: str | None = None, environ=None, home=None) -> Path:
    environ = os.environ if environ is None else environ
    # Respect the very same explicit override used by resolve_edit_tracker.util.
    if environ.get('RET_DATA_DIR'):
        return Path(environ['RET_DATA_DIR']).expanduser()
    platform = platform or ('macos' if sys.platform == 'darwin' else 'windows')
    home = Path.home() if home is None else Path(home)
    if platform == 'macos':
        return home / 'Library' / 'Application Support' / 'Stintory'
    return Path(environ.get('APPDATA') or str(home)) / 'ResolveEditTracker'


def legacy_mac_location(home=None):
    home = Path.home() if home is None else Path(home)
    return home / 'Library' / 'Application Support' / 'CutSync'


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _files(root: Path):
    if root.is_symlink():
        raise DataSafetyError(f'Data directory is a symbolic link; verify it manually: {root}')
    files = []
    def fail_on_walk_error(exc):
        raise DataSafetyError(f'Cannot read entire user data folder: {exc}')

    for folder, dirs, names in os.walk(root, followlinks=False, onerror=fail_on_walk_error):
        base = Path(folder)
        for directory in dirs:
            if (base / directory).is_symlink():
                raise DataSafetyError(f'Symbolic link inside data directory: {base / directory}')
        for name in names:
            source = base / name
            if source.is_symlink() or not source.is_file():
                raise DataSafetyError(f'Unexpected file type inside data directory: {source}')
            files.append(source.relative_to(root))
    return sorted(files)


def _validate_user_files(root: Path):
    # An invalid history is NOT discarded. Keep the verified backup and refuse
    # to proceed until the user has inspected the original data.
    types = {'sessions.json': list, 'render_jobs.json': dict, 'current.json': dict, 'settings.json': dict}
    for name, expected in types.items():
        p = root / name
        if p.exists():
            try:
                with p.open('r', encoding='utf-8') as f:
                    data = json.load(f)
            except (OSError, ValueError, UnicodeError) as exc:
                raise DataSafetyError(f'Existing {name} cannot be read; nothing has been replaced. Inspect {p}') from exc
            if not isinstance(data, expected):
                raise DataSafetyError(f'Existing {name} has an unexpected format; nothing has been replaced: {p}')


def backup_existing(directory: Path) -> Path | None:
    """Create a complete verified snapshot outside the data dir, never overwrite it."""
    root = Path(directory).expanduser()
    if not root.exists():
        return None  # Fresh installation: do not create or remove user files.
    if not root.is_dir():
        raise DataSafetyError(f'The data location is not a directory: {root}')
    originals = _files(root)
    if Path('BACKUP-MANIFEST.json') in originals:
        raise DataSafetyError('A BACKUP-MANIFEST.json file already exists in your data; back it up manually first.')
    if not originals:
        return None
    # Backups are siblings, not nested, so repeated upgrades cannot recurse.
    backup_parent = root.parent / (root.name + '-backups')
    if backup_parent.is_symlink():
        raise DataSafetyError(f'Unsafe backup folder: {backup_parent}')
    backup_parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix='.incomplete-stintory-', dir=backup_parent))
    finished = backup_parent / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '-' + uuid.uuid4().hex[:8])
    try:
        manifest = {'source': str(root.resolve()), 'created_utc': datetime.now(timezone.utc).isoformat(), 'files': {}}
        for relative in originals:
            src, dst = root / relative, staging / relative
            dst.parent.mkdir(parents=True, exist_ok=True)
            stat_before = src.stat()
            source_hash = _digest(src)
            shutil.copy2(src, dst)
            stat_after = src.stat()
            if (stat_before.st_size, stat_before.st_mtime_ns) != (stat_after.st_size, stat_after.st_mtime_ns):
                raise DataSafetyError(f'Data changed during backup; quit Stintory and retry: {src}')
            if _digest(dst) != source_hash or _digest(src) != source_hash:
                raise DataSafetyError(f'Backup verification failed; original data remains unchanged: {src}')
            manifest['files'][relative.as_posix()] = {'sha256': source_hash, 'bytes': stat_before.st_size}
        (staging / 'BACKUP-MANIFEST.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
        # Guard against a new or removed source file during snapshot.
        if _files(root) != originals:
            raise DataSafetyError(f'Data directory changed during backup; quit Stintory and retry: {root}')
        for relative in originals:
            if _digest(root / relative) != manifest['files'][relative.as_posix()]['sha256']:
                raise DataSafetyError(f'User data changed while backup was running; quit Stintory and retry: {root / relative}')
        staging.rename(finished)
    except Exception:
        # We only remove a newly created, incomplete temporary copy, NEVER data.
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return finished


def prepare_upgrade(platform=None, environ=None, home=None):
    target = data_location(platform=platform, environ=environ, home=home)
    if platform == 'macos' and not (environ or os.environ).get('RET_DATA_DIR'):
        legacy = legacy_mac_location(home)
        # Do not silently choose between two histories and lose one of them.
        if target.exists() and legacy.exists():
            raise DataSafetyError(f'Both new and old macOS history folders exist; no data was changed. Back up and reconcile manually: {target} | {legacy}')
        if legacy.exists():
            target = legacy
    backup = backup_existing(target)
    if target.exists():
        _validate_user_files(target)
    return target, backup


def main():
    parser = argparse.ArgumentParser(description='Preserve history before a Stintory upgrade')
    parser.add_argument('--platform', choices=['windows', 'macos'], required=True)
    args = parser.parse_args()
    try:
        directory, snapshot = prepare_upgrade(platform=args.platform)
        print(f'User data location: {directory}')
        if snapshot:
            print(f'Verified, read-only upgrade backup: {snapshot}')
        else:
            print('No existing data files to back up. No files were deleted.')
        print('DATA PRESERVATION CHECK PASSED. Existing history and settings are untouched.')
        return 0
    except (DataSafetyError, OSError) as exc:
        print(f'STOP: upgrade cancelled to protect existing history: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
