"""Read-only local integrity report for Stintory sessions and unverified intervals.

This tool never changes sessions, current checkpoint, or settings. It is not a
substitute for independent time measurements when the Resolve API is offline.
"""
import argparse
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resolve_edit_tracker.store import SessionStore
from resolve_edit_tracker.models import Session
from resolve_edit_tracker.util import read_json
import os


UNVERIFIED = re.compile(r'\((?:untracked:|verification lost at)', re.IGNORECASE)


def assess(directory):
    """Return (report lines, warnings, error count); do not write to disk."""
    lines = []
    warnings = []
    errors = 0
    path = Path(directory)
    if not path.is_dir():
        return [f'No data folder at {path}'], ['Data directory not found.'], 1
    try:
        store = SessionStore(str(path), readonly=True)
    except (RuntimeError, OSError, ValueError) as exc:
        return ['Session history could not be loaded safely. Original file unchanged.'], [str(exc)], 1

    lines.append(f'Data folder: {path}')
    lines.append(f'Saved sessions: {len(store.sessions)}')
    lines.append(f'Saved time including manual and Windows entries: {sum(s.duration_sec for s in store.sessions)/3600:.3f} h')
    for n, s in enumerate(store.sessions, 1):
        page_sum = sum(s.page_seconds.values())
        timeline_sum = sum(s.timeline_seconds.values())
        wall = s.end - s.start
        if not math.isfinite(wall) or s.duration_sec > wall + 2:
            warnings.append(f'Session {n} ({s.project}): measured duration exceeds wall-clock span.')
            errors += 1
        if s.page_seconds and abs(page_sum - s.duration_sec) > 2:
            warnings.append(f'Session {n} ({s.project}): page totals differ from duration by {abs(page_sum-s.duration_sec):.1f}s.')
            errors += 1
        if s.timeline_seconds and abs(timeline_sum - s.duration_sec) > 2:
            warnings.append(f'Session {n} ({s.project}): timeline totals differ from duration by {abs(timeline_sum-s.duration_sec):.1f}s.')
            errors += 1
        if UNVERIFIED.search(s.note):
            warnings.append(f'Session {n} ({s.project}): API interruption/unverified time. Check notes before billing.')
        if '(recovered)' in s.note:
            warnings.append(f'Session {n} ({s.project}): recovered after abnormal shutdown. Review duration.')
    # In-flight checkpoint is distinct from history; do not count it as saved history.
    current = None
    checkpoint = Path(store.current_path)
    if checkpoint.exists():
        try:
            data = read_json(checkpoint)
            if not isinstance(data, dict):
                raise ValueError('invalid or unreadable JSON')
            current = Session.from_json(data)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            # Never call SessionStore.load_current() here: that would rename
            # a corrupt checkpoint, violating the audit's read-only contract.
            warnings.append('Current session checkpoint could not be read: %s' % exc)
            errors += 1
    if current is not None:
        lines.append(f'Active checkpoint: {current.project}, {current.duration_sec/60:.1f} verified minutes (not yet committed)')
        if UNVERIFIED.search(current.note):
            warnings.append('Active checkpoint contains an unverified interval. Billing is suspended while disconnected.')
    if not warnings:
        lines.append('Basic history consistency checks: PASS; no flagged gaps detected.')
    else:
        lines.append(f'Items to review: {len(warnings)} ({errors} mathematical/structural errors)')
    return lines, warnings, errors


def main(argv=None):
    parser = argparse.ArgumentParser(description='Read-only check of Stintory tracking history')
    parser.add_argument('--data-dir', default=None, help='override the local data folder')
    args = parser.parse_args(argv)
    if args.data_dir:
        directory = args.data_dir
    elif sys.platform == 'darwin':
        directory = os.path.expanduser('~/Library/Application Support/Stintory')
    else:
        directory = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'),
                                 'ResolveEditTracker')
    lines, warnings, errors = assess(directory)
    print('\n'.join(lines))
    for warning in warnings:
        print('REVIEW: ' + warning)
    print('This is a consistency check, not independent proof of time worked.')
    return 2 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
