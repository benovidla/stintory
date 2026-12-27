"""Local 1.0.3 feature safety: render is a subset, never extra billable time."""
import tempfile
import unittest
from pathlib import Path
from test_state import World
from resolve_edit_tracker.models import Session, Settings
from resolve_edit_tracker.dashboard import aggregate
from resolve_edit_tracker.fmt import build_stats
from resolve_edit_tracker.store import SessionStore
from resolve_edit_tracker import models


class RenderingAndSilentTests(unittest.TestCase):
    def test_persist_render_subset_and_load_legacy_json(self):
        s=Session('P',1800000000,1800000060,60,30,'EUR',
                  page_seconds={'deliver':40,'edit':20}, timeline_seconds={'Main':60}, render_seconds=35)
        j=s.to_json()
        self.assertEqual(j['renderSeconds'],35)
        self.assertEqual(Session.from_json(j).render_seconds,35)
        self.assertEqual(Session.from_json({k:v for k,v in j.items() if k!='renderSeconds'}).render_seconds,0)
        self.assertEqual(s.earnings,0.5)
        with self.assertRaises(ValueError):
            Session('P',0,10,10,30,'EUR',render_seconds=11).validate()

    def test_render_tracking_separate_from_project_and_page(self):
        w=World()
        w.step(12)
        w.status.page='deliver'
        w.status.rendering=True
        w.step(21)
        s=w.app.current
        self.assertIsNotNone(s)
        self.assertGreaterEqual(s.render_seconds,20)
        self.assertLessEqual(s.render_seconds,s.duration_sec)
        self.assertEqual(s.duration_sec,sum(s.page_seconds.values()))
        self.assertEqual(s.duration_sec,sum(s.timeline_seconds.values()))
        p=aggregate([s])['Proj A']
        self.assertAlmostEqual(p['render'],s.render_seconds)
        self.assertAlmostEqual(p['total'],s.duration_sec)
        self.assertAlmostEqual(build_stats([],s,'Proj A',w.t).project_render_sec,s.render_seconds)
        before=s.render_seconds
        w.status.rendering=False
        w.status.page='edit'
        w.step(9)
        self.assertAlmostEqual(s.render_seconds,before)
        self.assertGreater(s.duration_sec,s.render_seconds)

    def test_render_can_continue_out_of_foreground_when_enabled(self):
        w=World(trackOnlyWhenFrontmost=True,pauseDuringRenders=True)
        w.step(12)
        w.status.rendering=True
        w.status.page='deliver'
        w.fg=(400,'chrome.exe')
        w.step(11)
        self.assertTrue(w.app.is_actively_tracking)
        self.assertGreater(w.app.current.render_seconds,7)
        self.assertIsNone(w.app.away_since)

    def test_render_away_not_counted_when_exemption_off(self):
        w=World(trackOnlyWhenFrontmost=True,pauseDuringRenders=False)
        w.step(12)
        before=w.app.current.duration_sec
        w.status.rendering=True
        w.fg=(400,'chrome.exe')
        w.step(12)
        self.assertAlmostEqual(w.app.current.duration_sec,before)
        self.assertEqual(w.app.current.render_seconds,0)

    def test_connection_loss_does_not_invent_render_time(self):
        w=World()
        w.step(12)
        w.status.rendering=True
        w.step(7)
        before=w.app.current.render_seconds
        w.conn=models.api_unavailable('disconnected')
        w.app.handle(w.status, w.conn)  # failure acknowledged by monitor
        w.step(13)
        self.assertAlmostEqual(w.app.current.render_seconds,before)

    def test_ignore_or_manual_pause_prevents_render_time(self):
        w=World()
        w.app.set_project_ignored('Proj A',True)
        w.status.rendering=True
        w.step(10)
        self.assertIsNone(w.app.current)
        w.app.set_project_ignored('Proj A',False)
        w.step(12)
        w.app.pause_tracking()
        self.assertIsNone(w.app.current)
        w.step(12)
        self.assertIsNone(w.app.current)

    def test_silent_persists_without_changing_original_sound_preference(self):
        with tempfile.TemporaryDirectory() as d:
            w=World(tmp=d)
            w.app.update_settings(silentMode=True,playSoundOnStart=True)
            reread=Settings.from_json(__import__('json').loads(Path(d,'settings.json').read_text()))
            self.assertTrue(reread.silentMode)
            self.assertTrue(reread.playSoundOnStart)
            w.app.update_settings(silentMode=False)
            self.assertFalse(Settings.from_json(__import__('json').loads(Path(d,'settings.json').read_text())).silentMode)

    def test_render_does_not_corrupt_old_session_file(self):
        with tempfile.TemporaryDirectory() as d:
            st=SessionStore(d)
            st.append(Session('P',1800000000,1800000010,10,10,'EUR',page_seconds={'edit':10}))
            st.append(Session('P',1800000020,1800000030,10,10,'EUR',page_seconds={'deliver':10},render_seconds=7))
            again=SessionStore(d)
            self.assertEqual([x.render_seconds for x in again.sessions],[0,7])
            self.assertEqual([x.duration_sec for x in again.sessions],[10,10])

if __name__=='__main__':unittest.main()
