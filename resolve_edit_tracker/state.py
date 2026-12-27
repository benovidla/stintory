"""Tracker state machine: start / stop / idle / away logic, session bookkeeping, stats.

A direct port of AppState.swift. Everything here runs on the UI thread: the monitor's
worker thread hands statuses over through the UI queue, so no locking is needed.
Clock, idle source and foreground-window source are injectable for testing.
"""

from .i18n import tr
import dataclasses
import math
import os
import time

from . import csvio, fmt, models, winapi
from .models import (IDLE_PAUSED, MANUALLY_PAUSED, NOT_IN_PROJECT, TRACKING, ResolveStatus,
                     Session, Settings, page_display)
from .store import SessionStore
from .util import Log, read_json, write_json_atomic

# Timings (seconds), same values as the macOS app.
MAX_BUSY_SEC = 15 * 60          # stop if Resolve stays off-page this long while tracking
# Explicit manual pause must never auto-resume.
START_GRACE = 4
SWITCH_GRACE = 6
AWAY_GRACE_SEC = 90
HARD_IDLE_SEC = 30 * 60
SLEEP_GAP_SEC = 30              # a tick gap this big means the PC slept (or the app was frozen)
# Probe nominally reports every two seconds. Stop attributing time when the
# most recent *verified* sample is stale; never invent work during API outages.
STATUS_FRESHNESS_SEC = 4.5
CONNECTION_WARNING_AFTER_SEC = 12

FRESH, RESUME, PROJECT_SWITCH = "fresh", "resume", "projectSwitch"
RESOLVE_EXE = "resolve.exe"


class AppState:
    def __init__(self, store=None, clock=time.time, idle_fn=winapi.idle_seconds,
                 foreground_fn=winapi.foreground_info, toast_fn=None,
                 launch_command="", autostart_get=winapi.autostart_enabled,
                 autostart_set=winapi.autostart_set, own_pid=None):
        self.clock = clock
        self.idle_fn = idle_fn
        self.foreground_fn = foreground_fn
        self.toast_fn = toast_fn or (lambda **kw: None)
        self.launch_command = launch_command
        self._autostart_set = autostart_set
        self.own_pid = own_pid if own_pid is not None else os.getpid()

        self.store = store or SessionStore()
        from .review import GapReview
        self.review = GapReview(self.store.directory)
        from .render_jobs import RenderLedger
        self.render_ledger = RenderLedger(self.store.directory)
        self.settings_path = self.store.settings_path
        raw=read_json(self.settings_path)
        if os.path.exists(self.settings_path) and not isinstance(raw,dict):
            raise RuntimeError("Cannot load settings. Original file preserved.")
        self.settings = Settings.from_json(raw)
        if self.settings.trackingPaused: self.render_ledger.exclude()
        for name in self.settings.ignoredProjects: self.render_ledger.exclude(name)

        # published state
        self.state = MANUALLY_PAUSED if self.settings.trackingPaused else NOT_IN_PROJECT
        self.status = models.OFFLINE
        self.connection = models.RESOLVE_NOT_RUNNING
        self.stats = models.Stats()
        self.elapsed = 0.0
        self.note_draft = ""

        # internals
        self.current = None
        self.active_project = None
        self.last_tick = clock()
        self.tick_count = 0
        self.last_in_project_at = clock()
        self.last_known_page = "edit"
        self.busy_since = None
        self.announced_project = None
        self.active_while_paused_sec = 0.0
        self.last_stats_at = 0.0
        self.probe_reported = False
        self.pending_project = None
        self.pending_project_since = 0.0
        self.away_since = None
        self.last_resolve_frontmost = False
        self.foreground_observation = "not_checked"
        self.last_tick_reason = "not_started"
        self.last_tick_credit = 0.0
        self.last_tick_idle = None
        self.last_tick_interval = 0.0
        self.render_probe_enabled = True
        self.last_verified_status_at = None
        self.last_project_at = None
        self.resumed_at = None
        self.reenabled_at = {}
        self.save_pending = False
        self.settings_unsaved = False
        self.checkpoint_unsaved = False
        self.unverified_since = None
        self.unverified_marker = None
        self.unverified_warned = False
        self.timecode_context = None
        self.last_timecode = None
        self.timecode_moved_at = None
        self.idle_pause_reason = "idle"                # "idle" | "away"
        self.toggle_file = os.path.join(self.store.directory, "toggle.pause")

        Log.write("— launch —")
        self._recover_crashed_session()
        self.review.recover(self.store)
        self.review_pid = None
        self.last_resolve_pid = None
        self._rebuild_stats(force=True)
        self.settings.launchAtLogin = autostart_get()

    # ------------------------------------------------------------------ presence

    @staticmethod
    def _presence(s):
        if not s.running:
            return ("resolveGone", None)
        if not s.api_ok:
            return ("apiDown", None)
        if not s.project:
            return ("noProject", None)
        return ("busy", s.project) if not s.in_project else ("editing", s.project)

    @staticmethod
    def _stop_grace(kind):
        return {"resolveGone": 4, "apiDown": 10, "noProject": 4}.get(kind, float("inf"))

    @property
    def store_directory(self):
        return self.store.directory

    @property
    def sessions(self):
        return self.store.sessions

    @property
    def project_names(self):
        names = {s.project for s in self.store.sessions}
        if self.status.project:
            names.add(self.status.project)
        if self.active_project:
            names.add(self.active_project)
        return sorted(names, key=str.lower)

    # ------------------------------------------------------------------ explicit tracking policy

    def is_ignored(self, project):
        """A project exclusion is deliberately name-based, not history-based.

        Ignore rules affect *future automatic tracking only*. Past sessions and
        manually entered time are never edited or deleted.
        """
        return bool(project) and project.strip().casefold() in {
            name.strip().casefold() for name in self.settings.ignoredProjects
        }

    @property
    def current_project_ignored(self):
        return self.is_ignored(self.status.project)

    def set_project_ignored(self, project, ignored=True):
        if not isinstance(project, str) or not project.strip():
            return False
        name = project.strip()[:256]
        names = [x for x in self.settings.ignoredProjects
                 if x.strip().casefold() != name.casefold()]
        if ignored:
            names.append(name)
        if names == self.settings.ignoredProjects:
            return False
        self._stop_review()
        self.update_settings(ignoredProjects=names)
        if ignored:
            self.render_ledger.exclude(name)
        else:
            self.reenabled_at[name.casefold()] = self.clock()
        if self.current is not None and self.is_ignored(self.current.project):
            self._end_session("(stopped: project excluded from tracking)")
            self.active_project = None
            self.pending_project = None
            self.state = MANUALLY_PAUSED if self.settings.trackingPaused else NOT_IN_PROJECT
            self.elapsed = 0.0
        # Re-enabling recording requires a fresh live status (and normal grace).
        # A user action must not count the preceding unknown seconds.
        if not ignored and self.status.project and self.status.project.strip().casefold() == name.casefold():
            self.announced_project = self.status.project
            self.pending_project = None
        Log.write(("Ignored project: " if ignored else "Unignored project: ") + name)
        self._rebuild_stats(force=True)
        return True

    def pause_tracking(self):
        if self.settings.trackingPaused:
            return
        self._stop_review()
        self.update_settings(trackingPaused=True)
        self.render_ledger.exclude()
        if self.current is not None:
            self._end_session("(paused manually)")
        self.state = MANUALLY_PAUSED
        self.active_project = None
        self.pending_project = None
        self.elapsed = 0.0
        Log.write("Tracking manually paused until user resumes")
        self._rebuild_stats(force=True)

    def resume_tracking(self):
        if not self.settings.trackingPaused:
            return
        if self.save_pending:
            self._retry_save()
        self.update_settings(trackingPaused=False)
        self.resumed_at = self.clock()
        self.render_ledger.interrupt()
        self.state = NOT_IN_PROJECT
        self.active_project = None
        self.pending_project = None
        self.announced_project = self.status.project  # no surprise sound on manual resume
        self.last_tick = self.clock()
        self.elapsed = 0.0
        Log.write("Tracking manually resumed; awaiting fresh project verification")
        self._rebuild_stats(force=True)

    # ------------------------------------------------------------------ crash recovery / sleep

    def _recover_crashed_session(self):
        s = self.store.load_current()
        if s is None:
            return
        # Older checkpoints can contain duration without page detail; preserve it.
        s.duration_sec = max(s.duration_sec, sum(s.page_seconds.values()))
        s.render_seconds = min(s.duration_sec, s.render_seconds)
        s.end = max(s.end, s.start + s.duration_sec)
        if s.duration_sec >= 1 and not any(x.id == s.id for x in self.store.sessions):
            s.note = " ".join(x for x in ["(recovered)", s.note] if x)
            self.store.append(s)
        self.store.save_current(None)

    def _stop_review(self):
        self.review.stop()
        self.review.candidates.clear()
        self.review_pid = None

    def _match_review(self, status):
        review = self.review
        review.stop()
        candidates = review.candidates
        review.candidates = {}
        session = self.current
        if (not candidates or not session or not status.in_project or self.save_pending
                or self.settings.trackingPaused or self.settings.ignoredProjects
                or status.project != session.project or self.pending_project
                or session.render_rate is not None):
            return
        info = self.foreground_fn()
        if not info or info[1] not in (RESOLVE_EXE, "resolve") or not winapi.project_title_matches(info[0], session.project):
            return
        for key,pid in candidates.items():
            start,end,owner = review.pending[key]
            if owner != session.id or pid != info[0] or end > self.clock():
                continue
            if status.observed_at is not None and status.observed_at < end:
                continue
            try:
                review.finish(key,self.store,session.project,session.rate,session.currency,True)
                review.assigned += end-start
                session.note = (session.note + " (Windows ~%ds saved separately)" % round(end-start)).strip()
            except (OSError,ValueError):
                review.invalid = True
                break

    def _handle_sleep(self, slept_at):
        self._stop_review()
        if self.current is not None:
            self._end_session("(auto-stopped: PC sleep)", end_time=slept_at)
        if self.state == TRACKING:
            self.state = IDLE_PAUSED
        self.pending_project = None
        self.last_verified_status_at = None
        self.last_project_at = None
        self.render_ledger.interrupt()
        Log.write("💤 sleep / long gap")

    # ------------------------------------------------------------------ Resolve status handling

    def fresh_project(self):
        # Project-level actions do not require a billable page or timeline.
        return (self.status.has_project and self.connection.is_healthy
                and self.last_project_at is not None
                and 0 <= self.clock() - self.last_project_at <= STATUS_FRESHNESS_SEC)

    def _predates_resume(self, sample):
        if sample.observed_at is None:
            return False
        start = sample.observed_at - max(0, sample.probe_duration_ms or 0) / 1000
        cutoff = self.reenabled_at.get((sample.project or "").strip().casefold())
        return any(t is not None and start < t for t in (cutoff, self.resumed_at))

    def _fresh_status(self, now=None):
        now = self.clock() if now is None else now
        return (self.last_verified_status_at is not None
                and 0 <= now - self.last_verified_status_at <= STATUS_FRESHNESS_SEC)

    def _start_unverified_gap(self, now):
        if self.current is not None and self.unverified_since is None:
            self.unverified_since = now
            self.unverified_warned = False
            # Persist this warning at once: an app crash during the outage must
            # not make a recovered checkpoint look uninterrupted.
            self.unverified_marker = "(verification lost at %s UTC)" % time.strftime(
                "%Y-%m-%d %H:%M:%S", time.gmtime(now))
            self.current.note = " ".join(x for x in (self.current.note, self.unverified_marker) if x)
            self._checkpoint()
            Log.write("Tracking suspended: Resolve connection/heartbeat not verified (%s)" % self.current.project)
        elif (self.current is not None and self.unverified_since is not None
              and not self.unverified_warned
              and now - self.unverified_since >= CONNECTION_WARNING_AFTER_SEC):
            # One visible warning without sound, including when hidden in tray.
            self.unverified_warned = True
            self.toast_fn(title=("Windows ≈ " + fmt.hms(self.review.total)) if self.review.live else tr("Paused"),
                          subtitle=tr("Can't reach Resolve scripting"),
                          kind="switch", play_sound=False, sound_name="")
            Log.write("Tracking warning shown: unverified gap > %ds" % CONNECTION_WARNING_AFTER_SEC)

    def _finish_unverified_gap(self, now):
        if self.unverified_since is None:
            return
        gap = max(0.0, now - self.unverified_since)
        self.unverified_since = None
        if self.current is not None:
            note = self.current.note
            if self.unverified_marker:
                note = note.replace(self.unverified_marker, "").strip()
            if gap >= 1:
                # A visible note is deliberately kept in the normal history/export.
                # The gap is NOT added to billable page or timeline seconds.
                marker = "(untracked: Resolve data unavailable ~%ds)" % round(gap)
                note = " ".join(x for x in (note, marker) if x)
            self.current.note = note
            self._checkpoint()
        self.unverified_marker = None
        self.unverified_warned = False
        Log.write("Resolve tracking data resumed; excluded approximately %.1fs" % gap)

    def handle_render_queue(self, new_status, new_connection):
        now = self.clock()
        # Queue results are independent of idle, foreground, and active timeline.
        # Reject buffered observations even when Resolve is off-page.
        queue_fresh = new_status.observed_at is None or 0 <= now-new_status.observed_at <= STATUS_FRESHNESS_SEC
        if not self.render_probe_enabled:
            return
        if new_connection.is_healthy and new_status.has_project and queue_fresh:
            self.render_ledger.observe(new_status.project,new_status.project_id,new_status.render_jobs,
                                       not self.settings.trackingPaused and not self.is_ignored(new_status.project)
                                       and not self._predates_resume(new_status), now)
        else:
            self.render_ledger.interrupt()

    def request_render_import(self, expected_project=None):
        project = self.status.project
        if (not self.render_probe_enabled or not self.fresh_project() or self.render_ledger.error
                or self.settings.trackingPaused or self.is_ignored(project)
                or (expected_project is not None and expected_project != project)):
            return False
        self.render_ledger.request_import(project, self.clock())
        return True

    def handle(self, new_status, new_connection):
        self.probe_reported = True
        now = self.clock()
        # A buffered helper callback can arrive before Tk's first timer after wake.
        if now - self.last_tick > SLEEP_GAP_SEC:
            self._handle_sleep(self.last_tick)
            self.last_tick = now
        was_editing = (self.status.in_project and self.connection.is_healthy
                       and self._fresh_status(now))
        if not was_editing:
            self.pending_project = None
        if new_connection.is_healthy and new_status.observed_at is not None:
            # JSON can be buffered while a modal UI is open. The time when a
            # stale message is processed is not the time when Resolve was read.
            age = now - new_status.observed_at
            if not (0 <= age <= STATUS_FRESHNESS_SEC) or self._predates_resume(new_status):
                new_connection = models.api_unavailable("Delayed Resolve sample; waiting for new data")
        self.status = new_status
        self.last_project_at = ((new_status.observed_at if new_status.observed_at is not None else now)
                                if new_status.has_project and new_connection.is_healthy else None)
        self.connection = new_connection
        if new_connection.is_healthy and (self.review.previous or self.review.candidates):
            self._match_review(new_status)
        if new_connection.kind == "resolveNotRunning" or (new_connection.is_healthy and not new_status.in_project):
            self._stop_review()
        if new_status.in_project and new_connection.is_healthy:
            self.last_verified_status_at = new_status.observed_at if new_status.observed_at is not None else now
            # The first sample after a disconnection is evidence of the present,
            # not of the unknown seconds that preceded it.
            if not was_editing:
                if (self.current is not None and now - self.last_tick >= 5
                        and self.unverified_since is None):
                    self._start_unverified_gap(self.last_tick)
                self.last_tick = now
            self._finish_unverified_gap(now)
        else:
            self.last_verified_status_at = None
        if (not was_editing or not new_connection.is_healthy or not new_status.in_project
                or self.timecode_context != (new_status.project, new_status.timeline)):
            self.last_timecode = self.timecode_moved_at = None
        if new_connection.is_healthy and new_status.in_project:
            self.timecode_context = (new_status.project, new_status.timeline)
            self._note_timecode(new_status.timecode)
        if self.save_pending:
            return
        self._handle_inner(new_status, new_connection)
        self._rebuild_stats()

    def _handle_inner(self, new_status, new_connection):
        now = self.clock()
        kind, project = self._presence(new_status)
        if new_connection.kind in ("apiUnavailable", "probeUnavailable"):
            kind, project = "apiDown", None
        elif new_connection.kind == "resolveNotRunning":
            kind, project = "resolveGone", None
        if kind in ("editing", "busy"):
            self.last_in_project_at = now
        # A user choice always overrides the auto tracker, even if the helper
        # reconnects, reports an old project, or starts after application boot.
        if self.settings.trackingPaused:
            if self.current is not None:
                self._end_session("(paused manually)")
            self.state = MANUALLY_PAUSED
            self.pending_project = None
            self.active_project = None
            return
        if kind in ("editing", "busy") and self.is_ignored(project):
            if self.current is not None:
                self._end_session("(stopped: project excluded from tracking)")
            self.state = NOT_IN_PROJECT
            self.active_project = None
            self.pending_project = None
            return
        confirmed_out = (now - self.last_in_project_at) >= self._stop_grace(kind)

        if self.state == NOT_IN_PROJECT:
            if kind != "editing":
                self.pending_project = None
                return
            # The name must hold briefly before we start: filters the default
            # "Untitled Project" name Resolve flashes during load / modal tasks.
            if self.pending_project != project:
                self.pending_project = project
                self.pending_project_since = now
                return
            if now - self.pending_project_since < START_GRACE:
                return
            self.pending_project = None

            gated_out = (self.settings.trackOnlyWhenFrontmost
                         and not self._is_resolve_frontmost()
                         and not (self.settings.pauseDuringRenders and new_status.rendering))
            if self._is_idle_beyond_limit() or gated_out:
                self.state = IDLE_PAUSED
                self.idle_pause_reason = "away" if gated_out else "idle"
                self.active_project = project
                Log.write("• project open, waiting: %s (%s)" % (
                    "not in Resolve" if gated_out else "idle", project))
            else:
                # Reopening the same project after a brief Project Manager / API
                # hiccup must never replay the 'new project' sound.
                reason = RESUME if self.announced_project == project else FRESH
                self._enter_tracking(project, reason)

        elif self.state == TRACKING:
            if kind == "editing":
                if project == self.active_project:
                    self.pending_project = None
                elif self.pending_project != project:
                    self.pending_project = project
                    self.pending_project_since = now
                elif now - self.pending_project_since >= SWITCH_GRACE:
                    self._end_session("(auto-stopped: switched project)")
                    self._enter_tracking(project, PROJECT_SWITCH)
                    Log.write("⇄ switched project → %s" % project)
            elif kind == "busy":
                self.pending_project = None        # a modal task never accompanies a real switch
            elif kind == "apiDown":
                # Keep the ongoing session frozen and checkpointed. The monitor
                # may reconnect without Resolve or the project ever closing.
                # Actual OS exit still follows the independent resolveGone path.
                self.pending_project = None
            elif confirmed_out:
                note = self._stop_note(new_connection)
                self._end_session(note)
                self.state = NOT_IN_PROJECT
                self.active_project = None
                # Keep the last identity until a confirmed Resolve process exit:
                # a temporarily missing project must not trigger a fresh sound.
                self.pending_project = None
                Log.write("⏹ " + note)

        else:   # idle or manually paused
            # A different project after an idle pause needs normal verification.
            if kind == "editing" and project != self.active_project:
                self.state = NOT_IN_PROJECT
                self.active_project = None
                self.pending_project = project
                self.pending_project_since = now
                return
            if kind in ("noProject", "apiDown", "resolveGone") and confirmed_out:
                self.state = NOT_IN_PROJECT
                self.active_project = None
                if kind == "resolveGone":
                    self.announced_project = None
                self.pending_project = None

    @staticmethod
    def _stop_note(conn):
        return {
            "resolveNotRunning": "(auto-stopped: Resolve quit)",
            "apiUnavailable": "(auto-stopped: lost Resolve connection)",
            "probeUnavailable": "(auto-stopped: tracker helper stopped)",
            "connected": "(auto-stopped: project closed)",
        }[conn.kind]

    def _is_idle_beyond_limit(self, idle=None):
        if self.settings.idleMinutes <= 0:
            return False
        if self.settings.pauseDuringRenders and self.status.rendering:
            return False
        idle = self.idle_fn() if idle is None else idle
        return idle >= self.settings.idleMinutes * 60 and (not self.is_playing_back or idle >= HARD_IDLE_SEC)

    def _note_timecode(self, tc):
        if not tc or tc == self.last_timecode:
            return
        if self.last_timecode is not None:
            self.timecode_moved_at = self.clock()
        self.last_timecode = tc

    @property
    def is_playing_back(self):
        """A moving playhead (playback, scrubbing, Speed Editor jog) defeats the idle timer."""
        return self.timecode_moved_at is not None and 0 <= self.clock() - self.timecode_moved_at < 5

    def _is_resolve_frontmost(self):
        info = self.foreground_fn()
        if info is None:
            self.foreground_observation = "unknown"
            # Unknown foreground is NOT proof that the editor is actively
            # working in Resolve. Prefer an explicit, visible pause to false time.
            return False
        pid, exe = info
        self.last_resolve_pid = pid
        if pid == self.own_pid:
            self.foreground_observation = "tracker"
            # Preserve the last editor focus for our own controls.
            return self.last_resolve_frontmost
        self.foreground_observation = "resolve" if exe in (RESOLVE_EXE, "resolve") else ("unknown" if exe is None else "other")
        self.last_resolve_frontmost = (exe in (RESOLVE_EXE, "resolve"))
        return self.last_resolve_frontmost

    @property
    def tracking_gate_open(self):
        return ((not self.settings.trackOnlyWhenFrontmost) or self._is_resolve_frontmost()
                or (self.settings.pauseDuringRenders and self.status.rendering
                    and self.status.in_project and self.connection.is_healthy
                    and self._fresh_status()))

    def _enter_tracking(self, project, reason):
        if self.save_pending or self.settings.trackingPaused or self.is_ignored(project):
            # Last line of defense against an auto-resume path bypassing handle().
            return
        self._begin_session(project)
        self.state = TRACKING
        s = self.settings
        if reason == FRESH:
            Log.write("▶ start tracking: %s" % project)
            self.toast_fn(title=tr("Tracking started"), subtitle=project, kind="record",
                          play_sound=s.playSoundOnStart, sound_name=s.soundName)
        elif reason == RESUME:
            Log.write("▶ resume: %s" % project)
            if s.toastOnIdleResume:
                self.toast_fn(title=tr("Resumed"), subtitle=project, kind="record",
                              play_sound=False, sound_name=s.soundName)
        else:
            self.toast_fn(title=tr("Switched project"), subtitle=project, kind="switch",
                          play_sound=False, sound_name=s.soundName)
        self.announced_project = project

    # ------------------------------------------------------------------ per-second tick

    def tick(self):
        now = self.clock()
        dt = now - self.last_tick
        self.last_tick_interval = dt
        self.last_tick_credit = 0.0
        self.last_tick_reason = self.state
        self.foreground_observation = "not_checked"
        prev_tick = self.last_tick
        self.last_tick = now

        if dt > SLEEP_GAP_SEC:
            self._handle_sleep(prev_tick)
            dt = 0.0

        if self.settings_unsaved:
            self._save_settings()
        if self.save_pending:
            self.last_tick_reason = "save_pending"
            try:
                self._retry_save()
            except (OSError, ValueError):
                pass  # Stay frozen with a visible warning until storage recovers.
            return
        self._check_toggle_file()
        idle = self.idle_fn()
        self.last_tick_idle = idle
        pid = None
        waiting = getattr(self,'native_active',False) and self.connection.kind=="resolveNotRunning"
        unavailable = (waiting or self.connection.kind in ("apiUnavailable", "probeUnavailable")
                       or (self.status.in_project and not self._fresh_status(now)))
        # Without scripting we cannot exclude private projects reliably.
        if (unavailable and not self.settings.trackingPaused and not self.settings.ignoredProjects
                and 0 <= idle < 30):
            info = self.foreground_fn()
            if info and info[1] in (RESOLVE_EXE, "resolve"):
                pid = info[0]
                self.foreground_observation = "resolve"
        owner = self.current.id if self.current and not self.pending_project else ""
        proof = bool(pid and owner and pid == self.review_pid
                     and winapi.project_title_matches(pid, self.current.project))
        self.review.observe(now, dt, pid, owner, proof)

        if self.state == TRACKING:
            if self.settings.trackingPaused or self.is_ignored(self.active_project):
                self.last_tick_reason = "excluded"
                return
            self._tick_tracking(now, dt, idle)
        elif self.state == IDLE_PAUSED:
            # Input may have happened during an API outage or while Tk was busy.
            ready = not self._is_idle_beyond_limit(idle)
            if (ready and not self.settings.trackingPaused and not self.is_ignored(self.status.project)
                    and self.tracking_gate_open and self.status.in_project
                    and self.connection.is_healthy and self._fresh_status(now)):
                project = self.status.project
                self._enter_tracking(project, RESUME if self.announced_project == project else FRESH)
        elif self.state == MANUALLY_PAUSED:
            # Persistent user pause: no idle/activity heuristic may resume it.
            self.elapsed = 0.0
        else:
            self.elapsed = 0.0

        self.tick_count += 1
        if self.current is not None and self.tick_count % 2 == 0:
            self._checkpoint()
        self._rebuild_stats()

    def _tick_tracking(self, now, dt, idle):
        # A stale but previously healthy ResolveStatus MUST NOT be treated as
        # continued work. UI/tray visibility has no influence on this watchdog.
        if not self.connection.is_healthy or (self.status.in_project and not self._fresh_status(now)):
            self.last_tick_reason = "api_unverified"
            self._start_unverified_gap(now)
            self.elapsed = self.current.duration_sec if self.current else 0.0
            return
        if self.status.page_enum:
            self.last_known_page = self.status.page_enum

        # Freeze (don't accrue, don't stop) while the user works in another app.
        # Save the session if they stay away past the grace window.
        if (self.settings.trackOnlyWhenFrontmost and not self._is_resolve_frontmost()
                and not (self.settings.pauseDuringRenders and self.status.rendering)):
            self.last_tick_reason = "foreground_away"
            self.busy_since = None
            if self.away_since is None:
                self.away_since = now
            self.elapsed = self.current.duration_sec if self.current else 0.0
            if now - self.away_since >= AWAY_GRACE_SEC:
                self._end_session("(auto-stopped: switched away from Resolve)")
                self.state = IDLE_PAUSED
                self.idle_pause_reason = "away"
                self.elapsed = 0.0
                self.away_since = None
                Log.write("⏸ away from Resolve")
            return
        if self.away_since is not None:
            # The boundary second on returning from another app is not verified.
            dt = 0.0
            self.last_tick = now
        self.away_since = None

        if not self.status.in_project:
            # The API may retain the old project/timeline behind Project Manager.
            # Never accrue on an unknown page, even with idle disabled or playback.
            self.last_tick_reason = "no_verified_editing_page_or_timeline"
            if self.busy_since is None:
                self.busy_since = now
                Log.write("Tracking frozen: no active editing page")
            self.elapsed = self.current.duration_sec if self.current else 0.0
            if now - self.busy_since >= MAX_BUSY_SEC:
                self._end_session("(auto-stopped: Resolve inactive)")
                self.state = IDLE_PAUSED
                self.idle_pause_reason = "inactive"
                self.busy_since = None
            return
        self.busy_since = None

        # Decide before crediting this tick, including the first after a long render.
        if self._is_idle_beyond_limit(idle):
            self.last_tick_reason = "idle_limit"
            self._end_session("(auto-stopped: idle)")
            self.state = IDLE_PAUSED
            self.idle_pause_reason = "idle"
            return

        s = self.current
        self.last_tick_reason = "project_switch_pending" if s is not None and self.status.project != s.project else "tick_interval_not_credited"
        if (0 < dt < 5 and s is not None and self.connection.is_healthy
                and self.status.in_project and self.status.project == s.project):
            page = self.status.page_enum or self.last_known_page
            s.page_seconds[page] = s.page_seconds.get(page, 0.0) + dt
            tl = self.status.timeline or "—"
            s.timeline_seconds[tl] = s.timeline_seconds.get(tl, 0.0) + dt
            s.duration_sec = sum(s.page_seconds.values())
            # Render time is part of total session time, never an additional
            # billable session. Unknown or stale API samples are excluded.
            if self.status.rendering:
                s.render_seconds = min(s.duration_sec, s.render_seconds + dt)
                s.timeline_render[tl]=s.timeline_render.get(tl,0)+dt
            s.end = now
            self.review_pid = (self.last_resolve_pid if self.foreground_observation == "resolve"
                               and winapi.project_title_matches(self.last_resolve_pid, s.project) else None)
            self.last_tick_reason = "credited"
            self.last_tick_credit = dt
        self.elapsed = s.duration_sec if s else 0.0

    def _check_toggle_file(self):
        """`ResolveEditTracker.exe --toggle-pause` drops this file; handy for hotkey tools."""
        if os.path.exists(self.toggle_file):
            try:
                os.remove(self.toggle_file)
            except OSError:
                return
            self.toggle_pause()

    # ------------------------------------------------------------------ session bookkeeping

    def _begin_session(self, project):
        self.review.assigned = 0
        self.review_pid = None
        self.active_project = project
        self.busy_since = None
        self.away_since = None
        self.pending_project = None
        now = self.clock()
        self.current = Session(project=project, start=now, end=now, duration_sec=0.0,
                               rate=self.settings.rate_for(project),
                               currency=self.settings.currency, note="")
        from .business import render_rate
        self.current.render_rate=render_rate(self.settings,project)
        self.last_tick = now
        self._checkpoint()

    def _end_session(self, auto_note, end_time=None):
        self._stop_review()
        s = self.current
        if s is None:
            return
        if self.save_pending:
            self._retry_save()
            return
        now = self.clock()
        self._finish_unverified_gap(now)
        s.end = end_time if end_time is not None else now
        s.duration_sec = sum(s.page_seconds.values())
        user = self.note_draft.strip()
        s.note = " ".join(x for x in [s.note, user, auto_note] if x)
        if s.duration_sec >= 1:
            try:
                self.store.append(s)
            except (OSError, ValueError):
                # Never credit a closed session or overwrite its checkpoint.
                self.save_pending = True
                self._checkpoint()
                raise
        self.current = None
        self.checkpoint_unsaved = False
        self.store.save_current(None)
        self.note_draft = ""
        self.elapsed = 0.0
        self._rebuild_stats(force=True)

    def _checkpoint(self):
        try:
            self.store.save_current(self.current)
            self.checkpoint_unsaved = False
        except (OSError, ValueError):
            if not self.checkpoint_unsaved:
                Log.write("Cannot save session checkpoint. Retrying.")
            self.checkpoint_unsaved = True

    def _retry_save(self):
        self.store.append(self.current)
        self.store.save_current(None)
        self.current = None
        self.checkpoint_unsaved = False
        self.save_pending = False
        self.active_project = self.pending_project = None
        self.state = MANUALLY_PAUSED if self.settings.trackingPaused else NOT_IN_PROJECT
        self.note_draft = ""
        self.elapsed = 0.0
        self._rebuild_stats(force=True)

    # ------------------------------------------------------------------ user actions

    def toggle_pause(self):
        if self.settings.trackingPaused:
            self.resume_tracking()
        else:
            self.pause_tracking()

    def resolve_exited(self):
        """A confirmed OS process exit is not an API hiccup; save immediately."""
        self._stop_review()
        self.render_ledger.interrupt()
        self.status = models.OFFLINE
        self.connection = models.RESOLVE_NOT_RUNNING
        self.last_verified_status_at = None
        self.probe_reported = True
        if self.current is not None:
            self._end_session("(auto-stopped: Resolve quit)")
        self.state = MANUALLY_PAUSED if self.settings.trackingPaused else NOT_IN_PROJECT
        self.active_project = None
        self.pending_project = None
        self.announced_project = None
        self.elapsed = 0.0
        self._rebuild_stats(force=True)

    def flush_for_quit(self):
        self._stop_review()
        if self.current is not None:
            self._end_session("(app quit)")
        self.store.save_current(None)

    # ------------------------------------------------------------------ history editing

    def delete_sessions(self, ids):
        self.store.delete(ids)
        self._rebuild_stats(force=True)

    def update_session(self, session):
        s = session
        s.duration_sec = max(0.0, s.duration_sec)
        s.render_seconds = min(s.duration_sec, max(0.0, s.render_seconds))
        s.end = s.start + s.duration_sec
        if not s.page_seconds:
            s.page_seconds = {"edit": s.duration_sec}
        self.store.update(s)
        self._rebuild_stats(force=True)

    def add_manual_session(self, project, start, minutes, note, page):
        if not math.isfinite(minutes) or minutes<0: raise ValueError('Invalid session duration')
        dur = minutes * 60.0
        project = project.strip() or "Untitled"
        s = Session(project=project, start=start, end=start + dur, duration_sec=dur,
                    rate=self.settings.rate_for(project), currency=self.settings.currency,
                    note=note, page_seconds={page: dur}, timeline_seconds={}, manual=True)
        self.store.append(s)
        self._rebuild_stats(force=True)
        Log.write("＋ manual entry: %s %dm" % (s.project, int(minutes)))

    def clear_history(self):
        self.store.replace_all([])
        self.announced_project = None
        self._rebuild_stats(force=True)
        Log.write("history cleared")

    def import_sessions(self, text):
        imported = csvio.import_csv(text, self.settings.currency)
        if not imported:
            return 0
        self.store.replace_all(self.store.sessions + imported)
        self._rebuild_stats(force=True)
        return len(imported)

    def export_csv(self):
        return csvio.export_csv(self.store.sessions)

    # ------------------------------------------------------------------ settings

    def update_settings(self, **changes):
        old = self.settings
        from .currencies import billing_changes
        new = Settings.from_json(dataclasses.replace(old, **billing_changes(old, changes)).to_json())
        new.launchAtLogin = old.launchAtLogin
        self.settings = new
        self._save_settings()
        self._rebuild_stats(force=True)

    def _save_settings(self):
        try:
            write_json_atomic(self.settings_path, self.settings.to_json())
            self.settings_unsaved = False
        except OSError as e:
            if not self.settings_unsaved:
                Log.write("couldn't save settings: %r" % e)
            self.settings_unsaved = True

    # ------------------------------------------------------------------ derived

    def _rebuild_stats(self, force=False):
        now = self.clock()
        if not force and now - self.last_stats_at < 2:
            return
        self.last_stats_at = now
        # Cache completed sessions. Only the open session changes on a normal tick.
        project=self.status.project or self.active_project
        key=(self.store.version,project,time.localtime(now)[:3])
        if key!=getattr(self,'_stats_key',None) or force:
            self._stats_key=key
            self._base=fmt.build_stats(self.store.sessions,None,project,now)
        import copy
        self.stats=copy.deepcopy(self._base)
        if not self.current:return
        live=fmt.build_stats([],self.current,
                                     self.status.project or self.active_project, now)

        base=self.stats
        for field in ('today_sec','week_sec','project_total_sec','project_render_sec'):
            setattr(base,field,getattr(base,field)+getattr(live,field))
        for currency,value in live.project_money.items():
            base.project_money[currency]=base.project_money.get(currency,0)+value
        base.project_earnings=next(iter(base.project_money.values())) if len(base.project_money)==1 else 0
        pages=dict(base.breakdown)
        for k,v in live.breakdown:pages[k]=pages.get(k,0)+v
        base.breakdown=sorted(pages.items(),key=lambda x:-x[1])

    # ------------------------------------------------------------------ tray helpers

    @property
    def icon_kind(self):
        if self.review.error or self.save_pending or self.settings_unsaved or self.checkpoint_unsaved:
            return "warning"
        if self.settings.trackingPaused or self.current_project_ignored:
            return "paused"
        if self.connection.kind in ("apiUnavailable", "probeUnavailable") or (
                self.state == TRACKING and self.status.in_project and not self._fresh_status()):
            return "warning"
        if self.state == TRACKING and not self.is_actively_tracking:
            return "paused"
        return {TRACKING: "tracking", IDLE_PAUSED: "paused", MANUALLY_PAUSED: "paused",
                NOT_IN_PROJECT: "idle"}[self.state]

    @property
    def is_actively_tracking(self):
        return (not self.save_pending and not self.settings.trackingPaused and not self.current_project_ignored
                and self.state == TRACKING and self.connection.is_healthy and self._fresh_status()
                and self.status.in_project and self.status.project == self.active_project
                and self.away_since is None)

    @property
    def status_line(self):
        line = self._status_text()
        if self.review.error:
            return line + " · review CSV ⚠"
        if self.review.total > .001 and not self.settings.trackingPaused and not self.current_project_ignored:
            label = "Na kontrolu" if self.settings.language == "sk" else "review CSV"
            return line + " · " + label + " ≈ " + fmt.hms(self.review.total)
        return line

    def _status_text(self):
        if self.save_pending:
            return tr("Paused") + " · " + tr("Cannot save history")
        if self.checkpoint_unsaved:
            return tr("Cannot save history")
        if self.settings_unsaved:
            return tr("Cannot save settings")
        if self.settings.trackingPaused:
            return tr("Paused by you — resume manually")
        if self.current_project_ignored:
            return tr("Project excluded — no time recorded")
        if self.state == TRACKING:
            if not self.connection.is_healthy: return self.connection.short_label
            if self.status.in_project and not self._fresh_status():
                return tr("Can't reach Resolve scripting")
            if not self.status.has_project: return tr("Resolve open · no project")
            if not self.status.timeline: return tr("Waiting for timeline")
            if not self.status.in_project or self.status.project != self.active_project:
                return tr("Paused")
            if self.away_since is not None:
                return tr("Paused · switch to Resolve")
            if self.status.rendering:
                return tr("Tracking · Rendering")
            return tr("Tracking · %s") % (page_display(self.status.page_enum) if self.status.page_enum
                                      else (self.status.page or "—"))
        if self.state == IDLE_PAUSED:
            return tr("Paused · switch to Resolve") if self.idle_pause_reason == "away" else tr("Paused (idle)")
        if self.state == MANUALLY_PAUSED:
            return tr("Paused")
        k = self.connection.kind
        if k == "connected":
            if self.status.has_project:
                return tr("Waiting for timeline") if not self.status.timeline else tr("Paused")
            return tr("Resolve open · no project")
        return self.connection.short_label

    @property
    def tray_tooltip(self):
        name = self.status.project or self.stats.project or "Stintory"
        parts = [name, self.status_line]
        if self.settings.menuBarShowTime and self.state == TRACKING and self.status.project == self.active_project:
            parts.append(fmt.hms(self.elapsed))
        return " · ".join(parts)[:120]
