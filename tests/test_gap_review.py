import unittest, tempfile
from pathlib import Path
from test_state import World
from resolve_edit_tracker import models

class Review(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w=World(tmp=tmp.name)
        self.a=self.w.app
        self.w.conn=models.api_unavailable("failure")

    def test_missing_start(self):
        self.w.step(12)
        self.assertEqual(self.a.review.total,11)
        self.assertIsNone(self.a.current)
        self.assertNotIn("Proj A",Path(self.a.review.path).read_text())
        self.w.conn=models.CONNECTED
        self.w.step(10)
        self.assertEqual(self.a.review.total,11)
        self.assertLess(self.a.elapsed,10)

    def test_private(self):
        self.a.set_project_ignored("Private")
        self.w.step(10)
        self.assertFalse(Path(self.a.review.path).exists())

    def test_pause_idle_away(self):
        self.w.step(5)
        self.w.fg=(2,"browser")
        self.w.step(10)
        self.w.fg=(111,"resolve.exe")
        self.w.idle=40
        self.w.step(10)
        self.a.pause_tracking()
        self.w.idle=0
        self.w.step(10)
        self.assertEqual(self.a.review.total,4)

    def test_mid_session(self):
        self.w.conn=models.CONNECTED
        self.w.step(20)
        before=self.a.elapsed
        self.w.conn=models.probe_unavailable("timeout")
        self.w.step(276)
        self.assertEqual(self.a.elapsed,before)
        self.assertEqual(self.a.review.total,275)
        self.assertIn("review CSV",self.a.status_line)
