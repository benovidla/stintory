"""No automatic billing of ignored projects, and manual pause is truly manual."""
import json
import os
import tempfile
import unittest

from test_state import World
from resolve_edit_tracker.models import Settings
from resolve_edit_tracker.store import SessionStore
from resolve_edit_tracker.state import AppState


class TrackingControlsTests(unittest.TestCase):
    def test_ignore_active_project_immediately_stops_without_erasing_history(self):
        w = World(); w.step(25)
        before = w.app.current.duration_sec
        self.assertGreater(before, 10)
        w.app.set_project_ignored("Proj A")
        self.assertIsNone(w.app.current)
        self.assertEqual(w.app.state, "notInProject")
        self.assertEqual(len(w.app.sessions), 1)
        self.assertAlmostEqual(w.app.sessions[0].duration_sec, before)
        self.assertIn("excluded", w.app.sessions[0].note)
        w.step(300)
        self.assertIsNone(w.app.current)
        self.assertEqual(len(w.app.sessions), 1)
        self.assertIn("excluded", w.app.status_line.lower())
        self.assertEqual(w.app.icon_kind, "paused")

    def test_ignore_before_project_open_prevents_all_time_and_sound(self):
        w = World()
        w.app.set_project_ignored("  PROJ A  ")
        w.step(120)
        self.assertIsNone(w.app.current)
        self.assertFalse(w.toasts)
        self.assertEqual(w.app.sessions, [])

    def test_switch_into_ignored_project_stops_active_billing(self):
        w = World(); w.app.set_project_ignored("Proj B")
        w.step(30)
        w.status.project = "Proj B"; w.status.timeline = "TL2"
        w.step(35)
        self.assertIsNone(w.app.current)
        self.assertEqual(len(w.app.sessions), 1)
        self.assertNotIn("TL2", w.app.sessions[0].timeline_seconds)
        w.status.project = "Proj A"; w.status.timeline = "TL1"
        w.step(12)
        self.assertEqual(w.app.active_project, "Proj A")
        self.assertTrue(w.app.is_actively_tracking)

    def test_reenable_ignored_project_does_not_resume_without_fresh_status(self):
        w = World(); w.app.set_project_ignored("Proj A")
        w.step(40)
        w.app.set_project_ignored("Proj A", False)
        self.assertIsNone(w.app.current)
        w.step(9)
        self.assertTrue(w.app.is_actively_tracking)
        self.assertFalse(any(t.get('play_sound') for t in w.toasts))

    def test_pause_even_when_no_project_and_stays_paused_after_restart(self):
        w = World(); w.status.project = None; w.status.timeline = None
        w.app.pause_tracking()
        w.step(20)
        self.assertEqual(w.app.state, "manuallyPaused")
        w2 = World(tmp=w.tmp)
        self.assertTrue(w2.app.settings.trackingPaused)
        self.assertEqual(w2.app.state, "manuallyPaused")
        w2.step(120)
        self.assertIsNone(w2.app.current)
        w2.app.resume_tracking()
        w2.step(10)
        self.assertIsNotNone(w2.app.current)

    def test_pause_during_open_project_no_reboot_autostart(self):
        w = World(); w.step(30); w.app.pause_tracking()
        recorded = len(w.app.sessions)
        w.status.project = "Proj B"; w.status.timeline = "TL2"
        w.step(240)
        self.assertEqual(len(w.app.sessions), recorded)
        self.assertIsNone(w.app.current)
        self.assertTrue(w.app.settings.trackingPaused)
        self.assertIn("resume", w.app.status_line.lower())

    def test_persistent_exclusions_do_not_delete_old_sessions(self):
        w = World(); w.step(30); w.app.pause_tracking()
        old_ids = [s.id for s in w.app.sessions]
        old_data = (w.app.sessions[0].duration_sec, dict(w.app.sessions[0].timeline_seconds))
        w.app.set_project_ignored("Proj A")
        reloaded = World(tmp=w.tmp)
        self.assertTrue(reloaded.app.is_ignored("proj a"))
        self.assertEqual([s.id for s in reloaded.app.sessions], old_ids)
        self.assertEqual((reloaded.app.sessions[0].duration_sec, dict(reloaded.app.sessions[0].timeline_seconds)), old_data)
        reloaded.app.set_project_ignored("Proj A", False)
        self.assertEqual([s.id for s in reloaded.app.sessions], old_ids)

    def test_settings_parse_malformed_ignored_project_values_without_damage(self):
        settings = Settings.from_json({"ignoredProjects": [" Proj A ", "proj a", None, 7, " Proj B "]})
        self.assertEqual(settings.ignoredProjects, ["Proj A", "Proj B"])
        self.assertEqual(Settings.from_json({"ignoredProjects": "Proj A"}).ignoredProjects, [])
        self.assertFalse(Settings.from_json({}).trackingPaused)

    def test_unverified_api_cannot_start_ignored_or_unpause(self):
        from resolve_edit_tracker import models
        w = World(); w.app.pause_tracking(); w.step(10)
        w.conn = models.api_unavailable('temporary failure')
        w.step(25)
        self.assertTrue(w.app.settings.trackingPaused)
        self.assertIsNone(w.app.current)
        w.app.resume_tracking()
        w.app.set_project_ignored('Proj A')
        w.conn = models.CONNECTED
        w.step(20)
        self.assertIsNone(w.app.current)


if __name__ == '__main__':
    unittest.main()
