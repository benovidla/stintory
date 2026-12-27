"""Regression tests for real-world startup, tray and time-accounting failure modes."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from resolve_edit_tracker import models
from resolve_edit_tracker.app import TrackerApp
from resolve_edit_tracker.state import AppState, STATUS_FRESHNESS_SEC
from resolve_edit_tracker.store import SessionStore


class Rig:
    def __init__(self):
        self.dir = tempfile.TemporaryDirectory()
        self.now = 1_800_000_000.0
        self.idle = 0.0
        self.foreground = (22, 'resolve.exe')
        self.toasts = []
        self.app = AppState(
            store=SessionStore(self.dir.name), clock=lambda: self.now,
            idle_fn=lambda: self.idle, foreground_fn=lambda: self.foreground,
            toast_fn=lambda **kw: self.toasts.append(kw), own_pid=500,
            autostart_get=lambda: False, autostart_set=lambda *a: False,
        )
        self.app.update_settings(idleMinutes=5, playSoundOnStart=True)
        self.status = models.ResolveStatus(running=True, api_ok=True, page='edit',
                                           project='Client Project', timeline='Main Cut')

    def step(self, seconds=1, status=None, conn=models.CONNECTED, every=2):
        status = self.status if status is None else status
        for n in range(seconds):
            self.now += 1
            if every and n % every == 0:
                self.app.handle(status, conn)
            self.app.tick()

    def start(self):
        self.step(10)
        assert self.app.current is not None
        return self.app.current.id

    def close(self):
        self.dir.cleanup()


class ReliabilityTests(unittest.TestCase):
    def test_loss_and_return_same_project_does_not_split_or_replay_sound(self):
        rig = Rig()
        try:
            ident = rig.start()
            before = rig.app.current.duration_sec
            for _ in range(21):
                rig.step(1, conn=models.api_unavailable('not ready'))
            self.assertEqual(rig.app.current.id, ident)
            self.assertEqual(rig.app.state, models.TRACKING)
            self.assertEqual(rig.app.current.duration_sec, before)
            self.assertEqual(rig.app.icon_kind, 'warning')
            self.assertIn('verification lost', rig.app.current.note)
            with open(rig.app.store.current_path, encoding='utf-8') as fh:
                self.assertIn('verification lost', fh.read())
            rig.step(10)
            self.assertEqual(rig.app.current.id, ident)
            self.assertEqual(sum(bool(t.get('play_sound')) for t in rig.toasts), 1)
            self.assertEqual(len(rig.toasts), 2)
            self.assertFalse(rig.toasts[-1]['play_sound'])
            self.assertIn('untracked', rig.app.current.note)
            self.assertNotIn('verification lost', rig.app.current.note)
            self.assertGreater(rig.app.current.duration_sec, before)
        finally:
            rig.close()

    def test_silent_helper_hang_stops_billing_after_freshness_window(self):
        rig = Rig()
        try:
            rig.start()
            before = rig.app.current.duration_sec
            rig.step(21, every=0)
            self.assertLessEqual(rig.app.current.duration_sec - before, STATUS_FRESHNESS_SEC + 1)
            self.assertFalse(rig.app.is_actively_tracking)
            self.assertIn("Can't reach Resolve scripting", rig.app.status_line)
            self.assertEqual(rig.app.icon_kind, 'warning')
            rig.step(7)
            self.assertEqual(sum(bool(t.get('play_sound')) for t in rig.toasts), 1)
            self.assertEqual(len(rig.toasts), 2)
            self.assertFalse(rig.toasts[-1]['play_sound'])
            self.assertIn('untracked', rig.app.current.note)
        finally:
            rig.close()

    def test_crash_during_unverified_gap_recovery_preserves_warning(self):
        rig = Rig()
        try:
            rig.start()
            rig.step(6, conn=models.probe_unavailable('no heartbeat'))
            self.assertIn('verification lost', rig.app.current.note)
            recovered = AppState(store=SessionStore(rig.dir.name), clock=lambda: rig.now,
                                 idle_fn=lambda: 0, foreground_fn=lambda: (22,'resolve.exe'),
                                 autostart_get=lambda: False)
            self.assertEqual(len(recovered.sessions), 1)
            self.assertIn('verification lost', recovered.sessions[0].note)
            self.assertIn('recovered', recovered.sessions[0].note)
        finally:
            rig.close()

    def test_reopen_same_project_after_manager_no_second_sound(self):
        rig = Rig()
        try:
            rig.start()
            manager = models.ResolveStatus(running=True, api_ok=True, page='edit',
                                           project=None, timeline=None)
            rig.step(9, status=manager)
            self.assertEqual(rig.app.state, models.NOT_IN_PROJECT)
            rig.step(10)
            self.assertEqual(rig.app.state, models.TRACKING)
            self.assertEqual(len(rig.toasts), 1)
        finally:
            rig.close()

    def test_unknown_timeline_is_frozen_instead_of_inventing_unassigned_time(self):
        rig = Rig()
        try:
            rig.start()
            before = rig.app.current.duration_sec
            unknown = models.ResolveStatus(running=True, api_ok=True, page='edit',
                                            project='Client Project', timeline=None)
            rig.step(11, status=unknown)
            self.assertLessEqual(rig.app.current.duration_sec, before + 1)
            self.assertFalse(rig.app.is_actively_tracking)
        finally:
            rig.close()

    def test_delayed_sample_not_counted_as_live_editing(self):
        rig = Rig()
        try:
            ident = rig.start()
            before = rig.app.current.duration_sec
            rig.step(12, every=0)
            delayed = models.ResolveStatus(running=True, api_ok=True, page='edit',
                                            project='Client Project', timeline='Main Cut',
                                            observed_at=rig.now - 30)
            rig.app.handle(delayed, models.CONNECTED)
            self.assertEqual(rig.app.connection.kind, 'apiUnavailable')
            rig.step(6, every=0)
            self.assertEqual(rig.app.current.id, ident)
            self.assertLessEqual(rig.app.current.duration_sec - before, STATUS_FRESHNESS_SEC + 1)
            self.assertFalse(rig.app.is_actively_tracking)
            rig.step(8)
            self.assertEqual(rig.app.current.id, ident)
        finally:
            rig.close()

    def test_unknown_foreground_fails_closed(self):
        rig = Rig()
        try:
            rig.start()
            before = rig.app.current.duration_sec
            rig.foreground = None
            rig.step(12)
            self.assertLessEqual(rig.app.current.duration_sec, before + 1)
            self.assertFalse(rig.app.is_actively_tracking)
            rig.foreground = (22, 'resolve.exe')
            rig.step(8)
            self.assertGreater(rig.app.current.duration_sec, before)
        finally:
            rig.close()

    def test_multiple_api_outages_have_explicit_non_billable_notes(self):
        rig = Rig()
        try:
            rig.start()
            original = rig.app.current.duration_sec
            rig.step(9, conn=models.api_unavailable('slow API'))
            rig.step(8)
            rig.step(9, conn=models.probe_unavailable('hung helper'))
            rig.step(8)
            note = rig.app.current.note
            self.assertGreaterEqual(note.count('(untracked:'), 2)
            self.assertEqual(sum(bool(t.get('play_sound')) for t in rig.toasts), 1)
            self.assertGreater(rig.app.current.duration_sec, original)
        finally:
            rig.close()

    def test_confirmed_resolve_exit_preserves_measured_time(self):
        rig = Rig()
        try:
            rig.start()
            previous = rig.app.current.duration_sec
            rig.app.resolve_exited()
            self.assertIsNone(rig.app.current)
            self.assertEqual(len(rig.app.sessions), 1)
            self.assertEqual(rig.app.sessions[0].duration_sec, previous)
        finally:
            rig.close()

    def test_hide_during_resolve_start_does_not_quit_application(self):
        app = TrackerApp.__new__(TrackerApp)
        app.offline = False
        app.manual = True
        app.with_resolve = True
        app.resolve_seen = False
        app.icon = SimpleNamespace(visible=True)
        app.popup = Mock()
        app.quit = Mock()
        app._pending_hide_to_tray = False
        with patch('resolve_edit_tracker.winapi.resolve_process_running', return_value=False):
            app.hide_window()
        app.quit.assert_not_called()
        app.popup.hide.assert_called_once()

    def test_icon_loading_late_first_minimizes_then_hides(self):
        app = TrackerApp.__new__(TrackerApp)
        app.icon = SimpleNamespace(visible=False, icon=None, title='', update_menu=lambda: None)
        app.popup = Mock()
        app.offline = app.manual = False
        app.state = SimpleNamespace(icon_kind='idle', tray_tooltip='Stintory',state=models.NOT_IN_PROJECT)
        app._last_kind = app._last_title = app._last_pause_label = None
        app._pending_hide_to_tray = False
        with patch('resolve_edit_tracker.app.make_icon_image', return_value='image'):
            app.hide_window()
            app.popup.minimize.assert_called_once()
            app.icon.visible = True
            app._pause_label = lambda: 'Pause'
            app._refresh_tray()
        app.popup.hide.assert_called_once()
        self.assertFalse(app._pending_hide_to_tray)


if __name__ == '__main__':
    unittest.main()
