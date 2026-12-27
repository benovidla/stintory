"""Replays of delayed callbacks, queue transitions and user actions."""
import hashlib, json, tempfile, unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from resolve_edit_tracker import models, probe
from resolve_edit_tracker.app import TrackerApp
from resolve_edit_tracker.dashboard import Dashboard
from resolve_edit_tracker.render_jobs import RenderLedger
from test_state import World
from test_render_queue import job


class Boundaries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = World(tmp=tmp.name, idleMinutes=1)
        self.a = self.w.app
        self.l = self.a.render_ledger
        self.w.step(12)

    def test_return_after_idle_during_api_gap(self):
        w = self.w
        w.step(70, idle_follows=True)
        self.assertEqual(self.a.state, models.IDLE_PAUSED)
        w.conn = models.api_unavailable("busy")
        w.step(4)
        w.idle = 0
        w.step(6, idle_follows=True)
        self.assertIsNone(self.a.current)
        w.conn = models.CONNECTED
        w.step(6, idle_follows=True)
        self.assertTrue(self.a.is_actively_tracking)
        self.assertLessEqual(self.a.elapsed, 6)

    def test_idle_to_render_with_no_input(self):
        w = self.w
        w.step(70, idle_follows=True)
        w.status.rendering = True
        w.step(8, idle_follows=True)
        self.assertTrue(self.a.is_actively_tracking)
        self.assertGreater(self.a.current.render_seconds, 0)
        w.status.rendering = False
        before = self.a.elapsed
        w.step(4, idle_follows=True)
        self.assertIsNone(self.a.current)
        self.assertEqual(self.a.sessions[-1].duration_sec, before)

    def test_no_sound_after_manager_and_gated_start(self):
        w = self.w
        old = w.status
        w.status = replace(old, project=None, timeline=None)
        w.step(10)
        w.fg = (77, 'other.exe')
        w.status = old
        w.step(9)
        w.fg = (11, 'resolve.exe')
        w.step(6)
        self.assertTrue(self.a.is_actively_tracking)
        self.assertEqual(sum(bool(t['play_sound']) for t in w.toasts), 1)

    def test_idle_project_flicker_does_not_open_or_sound(self):
        w = self.w
        w.step(70, idle_follows=True)
        w.status = replace(w.status, project="Flicker")
        w.idle = 0
        w.step(2)
        self.assertIsNone(self.a.current)
        self.assertEqual(len(w.toasts), 1)

    def test_no_switch_on_unverified_gap(self):
        w = self.w
        w.status = replace(w.status, project="B", timeline="B1")
        w.step(2)
        w.t += 13
        self.a.handle(w.status, models.CONNECTED)
        self.a.tick()
        self.assertNotEqual(self.a.active_project, "B")
        self.assertFalse(self.a.is_actively_tracking)
        w.step(8)
        self.assertEqual(self.a.active_project, "B")

    def test_queued_refresh_before_tick_does_not_hide_sleep(self):
        w = self.w
        previous = self.a.current
        w.t += 600
        self.a.handle(w.status, models.CONNECTED)
        self.a.tick()
        self.assertEqual(len(self.a.sessions), 1)
        self.assertIn('sleep', self.a.sessions[0].note)
        self.assertEqual(self.a.sessions[0].end, w.t-600)
        self.assertEqual(self.a.sessions[0].duration_sec, previous.duration_sec)

    def test_manual_import_no_active_timeline(self):
        w = self.w
        w.status = replace(w.status, timeline=None)
        w.step(10)
        self.assertFalse(self.a.is_actively_tracking)
        self.assertTrue(self.a.request_render_import())
        self.a.handle_render_queue(replace(w.status,render_jobs=[job()]), models.CONNECTED)
        self.assertEqual(self.l.totals(), {'Proj A':62.345})
        w.t += 7
        self.assertFalse(self.a.request_render_import())

    def test_paused_queue_result_buffered_until_resume(self):
        w = self.w
        self.a.pause_tracking()
        w.t += 1
        status = replace(w.status, observed_at=w.t, render_jobs=[job(status='Rendering', pct=75)])
        w.t += 1
        self.a.resume_tracking()
        self.a.handle_render_queue(status, models.CONNECTED)
        w.t += 1
        self.a.handle_render_queue(replace(status, observed_at=w.t, render_jobs=[job()]), models.CONNECTED)
        self.assertEqual(self.l.totals(), {})

    def test_pause_even_on_history_save_failure(self):
        with patch.object(self.a.store, 'append', side_effect=OSError('disk error')):
            try:
                self.a.pause_tracking()
            except OSError:
                pass
            self.w.t += 1
            self.a.tick()
            self.assertEqual(self.a.last_tick_credit, 0)

    def test_dialog_does_not_change_import_target(self):
        panel = Dashboard.__new__(Dashboard)
        panel.state = self.a
        panel.selected = self.w.status.project
        panel.win = None
        def switch(*a, **k):
            self.w.status = replace(self.w.status, project="B")
            self.w.step(10)
            return True
        with patch("resolve_edit_tracker.dashboard.messagebox.askyesno", switch), patch("resolve_edit_tracker.dashboard.messagebox.showinfo"):
            panel._import_renders()
        self.assertIsNone(self.l.import_request)

    def test_equal_ids_different_projects(self):
        for name in ('P', 'Q'):
            self.l.observe(name, name+'-uid', [job(status='Ready',pct=0)], True, 1)
            self.l.observe(name, name+'-uid', [job()], True, 4)
        self.assertEqual(self.l.totals(), {'P':62.345,'Q':62.345})

    def test_no_cross_project_pending(self):
        self.l.observe("P","p",[job(status='Ready',pct=0)],True,1)
        self.l.observe("Q","q",[job()],True,3)
        self.assertEqual(self.l.totals(), {})

    def test_running_at_100_is_not_a_final_duration(self):
        self.l.observe("P","p",[],True,1)
        self.l.observe("P","p",[job(status='Rendering',ms=1000)],True,4)
        self.assertEqual(self.l.totals(), {})
        self.l.observe("P","p",[job()],True,7)
        self.assertEqual(self.l.totals(), {'P':62.345})

    def test_legacy_record_not_duplicated(self):
        k=hashlib.sha256(b'A').hexdigest()
        Path(self.l.path).write_text(json.dumps(dict(schema=1,records={k:dict(project='P',timeline='T',output='film',seconds=9)},pending={},blocked=[])))
        ledger=RenderLedger(self.w.tmp)
        ledger.request_import('P',1)
        ledger.observe('P','uid',[job()],True,4)
        self.assertEqual(ledger.totals(),{'P':9})

    def test_slow_list_still_reads_one_job(self):
        proj=SimpleNamespace(GetRenderJobList=lambda:[{'JobId':'A'}],GetUniqueId=lambda:'P',
                             GetRenderJobStatus=lambda _:dict(JobStatus='Complete',TimeTakenToRenderInMs=12345))
        with patch.object(probe, '_queue_backoff_until', 0), patch.object(probe.time, 'monotonic', side_effect=[0,0,.7,.8,.9]):
            _, jobs=probe.render_queue(proj,'P')
        self.assertEqual(jobs[0].get('milliseconds'),12345)

    def test_save_retry_keeps_closed_session_once(self):
        before = self.a.elapsed
        with patch.object(self.a.store, 'append', side_effect=OSError('full')):
            with self.assertRaises(OSError):
                self.a.set_project_ignored('Proj A')
            self.w.step(8)
            self.assertEqual(self.a.current.duration_sec, before)
            self.assertEqual(self.a.icon_kind, "warning")
        self.w.step(10)
        self.assertTrue(self.a.is_ignored('Proj A'))
        self.assertIsNone(self.a.current)
        self.assertEqual([s.duration_sec for s in self.a.sessions], [before])

    def test_checkpoint_error_is_visible_then_recovers(self):
        with patch.object(self.a.store, "save_current", side_effect=OSError("busy")):
            self.w.step(4)
            self.assertTrue(self.a.checkpoint_unsaved)
            self.assertEqual(self.a.icon_kind, "warning")
        self.w.step(4)
        self.assertFalse(self.a.checkpoint_unsaved)
        self.assertEqual(self.a.store.load_current().duration_sec, self.a.elapsed)

    def test_settings_error_retries_without_unlocking_pause(self):
        with patch("resolve_edit_tracker.state.write_json_atomic", side_effect=OSError("busy")):
            self.a.pause_tracking()
            self.w.step(5)
            self.assertTrue(self.a.settings_unsaved)
            self.assertIsNone(self.a.current)
        self.w.step(4)
        self.assertFalse(self.a.settings_unsaved)
        self.assertTrue(World(tmp=self.w.tmp).app.settings.trackingPaused)

    def test_same_id_missing_uuid_and_restart(self):
        self.l.observe('P','uid',[job(status='Rendering',pct=70)],True,1)
        self.l.observe('P',None,[job()],True,3)
        ledger=RenderLedger(self.w.tmp)
        ledger.request_import('P',4)
        ledger.observe('P','uid',[job()],True,6)
        self.assertEqual(ledger.totals(),{'P':62.345})

    def test_prior_blocklist_still_applies(self):
        k=hashlib.sha256(b'A').hexdigest()
        Path(self.l.path).write_text(json.dumps(dict(schema=1,records={},pending={},blocked=[k])))
        ledger=RenderLedger(self.w.tmp)
        ledger.request_import('P',1)
        ledger.observe('P','uid',[job()],True,4)
        self.assertEqual(ledger.totals(),{})

    def test_real_samples_on_both_edges_of_render(self):
        w = self.w
        original = w.status
        w.status = replace(original, rendering=True, page="deliver")
        w.step(20)
        w.status = replace(original, rendering=False)
        w.step(20)
        self.assertEqual(self.a.current.render_seconds,20)
        self.assertEqual(self.a.current.page_seconds["deliver"],20)
        self.assertEqual(self.a.current.duration_sec, sum(self.a.current.timeline_seconds.values()))

    def test_long_steady_session_no_drift(self):
        with patch.object(self.a.store, "save_current"):
            w = self.w
            before = self.a.elapsed
            for i in range(7200):
                w.t += (1.15 if i % 2 else .85)
                if i % 2 == 0:
                    self.a.handle(replace(w.status, observed_at=w.t-.2), models.CONNECTED)
                self.a.tick()
            self.assertAlmostEqual(self.a.elapsed-before, 7200, places=4)
            self.assertEqual(len(w.toasts), 1)
            self.assertEqual(self.a.elapsed, sum(self.a.current.timeline_seconds.values()))
            self.assertEqual(self.a.elapsed, sum(self.a.current.page_seconds.values()))

    def test_minimize_waits_for_tray_and_does_not_stop_session(self):
        app=TrackerApp.__new__(TrackerApp)
        app.icon=Mock(visible=False)
        app.state=self.a
        app._last_kind=app._last_title=app._last_pause_label=None
        app.popup=Mock()
        app.popup.is_minimized.return_value=True
        before=self.a.elapsed
        with patch('resolve_edit_tracker.app.winapi.IS_WIN', True), patch('resolve_edit_tracker.app.make_icon_image',return_value='icon'):
            app._refresh_tray()
            app.popup.hide.assert_not_called()
            app.icon.visible=True
            app._refresh_tray()
            app.popup.hide.assert_called_once()
            self.w.step(12)
        self.assertEqual(self.a.elapsed-before,12)
