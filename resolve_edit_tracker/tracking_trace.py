"""Local diagnostic trace for the unreleased reliability build.
No names, filenames, window titles, input contents or raw API errors are written.
Project/job tokens are randomized per application launch, not reversible names.
"""
import hashlib
import json
import math
import os
import secrets
import re
import time
from . import __version__
from .render_jobs import job_state, duration_seconds


class TrackingTrace:
    MAX_BYTES = 2_000_000

    def __init__(self, directory):
        self.path = os.path.join(directory, 'tracking-diagnostic.jsonl')
        self.key = secrets.token_bytes(32)
        self.run_id = secrets.token_hex(4)
        self.failed = False

    def token(self, value):
        if not value:
            return None
        return hashlib.blake2b(str(value).encode('utf-8'), key=self.key, digest_size=8).hexdigest()

    @staticmethod
    def number(value):
        return round(value, 3) if isinstance(value, (int, float)) and math.isfinite(value) else None

    def write(self, event, **fields):
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) >= self.MAX_BYTES:
                os.replace(self.path, self.path + '.previous')
            record = {'at': round(time.time(), 3), 'run': self.run_id, 'version': __version__, 'event': event, **fields}
            with open(self.path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(record, ensure_ascii=True, allow_nan=False, separators=(',', ':')) + '\n')
        except (OSError, ValueError, TypeError, OverflowError):
            # Diagnostic storage must never stop the actual tracker.
            self.failed = True

    @staticmethod
    def failure_code(conn):
        reason = conn.reason or ""
        if "scripting not responding" in reason: return "connect_no_proxy"
        if "scripting module not" in reason: return "module_unavailable"
        if "temporarily unavailable" in reason: return "api_exception"
        if "response took too long" in reason: return "snapshot_timeout"
        if "Delayed Resolve sample" in reason: return "delayed_sample"
        if "no response from the tracker helper" in reason: return "helper_timeout"
        if "helper disconnected" in reason: return "helper_disconnected"
        match = re.fullmatch(r"(?:Resolve API call unavailable|Unexpected Resolve API response): ([A-Za-z0-9_]{1,60})", reason)
        if match: return "api_method:" + match.group(1)
        return "unclassified" if reason else None

    def sample(self, status, conn, source, now):
        # Never pass raw status, reason, paths, or any unrelated application title.
        rows = status.render_jobs
        states = None if rows is None else []
        for row in (rows or []):
            if not isinstance(row, dict) or not row.get("status"):
                continue
            if len(states) >= 100: break
            states.append({'job': self.token(row.get('id')), 'status': job_state(row.get('status')),
                           'status_present': bool(row.get('status')),
                           'pct': self.number(row.get('percentage')), 'duration_sec': duration_seconds(row.get('milliseconds')),
                           'error': bool(row.get('error'))})
        self.write(source, connection=conn.kind, failure=self.failure_code(conn), running=status.running, api_ok=status.api_ok,
                   project=self.token(status.project), timeline=self.token(status.timeline), page=status.page_enum,
                   busy=status.busy, rendering=status.rendering, age_sec=self.number(now-status.observed_at) if status.observed_at is not None else None,
                   api_ms=self.number(status.probe_duration_ms), queue_size=len(rows) if rows is not None else None, jobs=states)

    def tick(self, state, hidden, os_missing):
        self.write('tick', state=state.state, reason=state.last_tick_reason,
                   credited_sec=self.number(state.last_tick_credit), interval_sec=self.number(state.last_tick_interval),
                   idle_sec=self.number(state.last_tick_idle), foreground=state.foreground_observation,
                   frontmost_only=state.settings.trackOnlyWhenFrontmost, idle_limit_min=state.settings.idleMinutes,
                   render_hold=state.settings.pauseDuringRenders, manually_paused=state.settings.trackingPaused,
                   ignored=state.current_project_ignored, project=self.token(state.status.project),
                   timeline=self.token(state.status.timeline), active_project=self.token(state.active_project),
                   connection=state.connection.kind, hidden=hidden, os_missing=os_missing,
                   api_fresh=state._fresh_status(), session_sec=self.number(state.current.duration_sec) if state.current else None,
                   review_seconds=self.number(state.review.total), review_error=state.review.error,
                   render_records=len(state.render_ledger.records), render_pending=len(state.render_ledger.pending),
                   render_store_error=bool(state.render_ledger.error))
