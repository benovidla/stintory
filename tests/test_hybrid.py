import os, tempfile, unittest
from unittest.mock import patch
from pathlib import Path
from test_state import World
from resolve_edit_tracker import models
from resolve_edit_tracker.review import GapReview

class Hybrid(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w=World(tmp=tmp.name)
        self.a=self.w.app
        self.r=self.a.review
        m=patch('resolve_edit_tracker.winapi.project_title_matches',return_value=True)
        self.title=m.start()
        self.addCleanup(m.stop)
        self.w.step(12)

    def outage(self,n=40):
        self.w.conn=models.probe_unavailable('timeout')
        self.w.step(n)
    def resume(self):
        self.w.conn=models.CONNECTED
        self.w.step(10)

    def test_delayed_reconnect(self):
        self.outage()
        self.w.status.observed_at=self.w.t-1
        self.a.handle(self.w.status,models.CONNECTED)
        self.assertEqual(self.r.total,39)
        self.assertFalse(self.r.assigned)

    def test_corrupt_interval(self):
        self.outage()
        self.r.stop()
        self.r.path.write_text("bad",encoding="utf-8")
        copy=GapReview(self.w.tmp)
        self.assertTrue(copy.error)
        self.assertEqual(copy.total,0)

    def test_exact_once(self):
        before=self.a.elapsed
        self.outage()
        self.assertEqual(self.r.total,39)
        self.assertEqual(self.a.elapsed,before)
        self.resume()
        self.assertEqual(self.r.total,0)
        self.assertEqual(len(self.a.sessions),1)
        self.assertEqual(self.a.sessions[0].duration_sec,39)
        self.assertEqual(self.a.sessions[0].rate,self.a.current.rate)
        self.a.flush_for_quit()
        w=World(tmp=self.w.tmp)
        self.assertEqual(sum(s.duration_sec for s in w.app.sessions),before+39+9)
        self.assertFalse(w.app.review.pending)

    def test_changed_project(self):
        self.outage()
        self.w.status.project='B'
        self.resume()
        self.assertEqual(self.r.total,39)
        self.assertEqual(self.r.assigned,0)

    def test_no_title_then_manual(self):
        self.title.return_value=False
        self.outage()
        self.resume()
        k=next(iter(self.r.pending))
        self.r.finish(k,self.a.store,'Proj A',20,'EUR')
        self.assertEqual(self.a.sessions[0].duration_sec,39)
        self.assertEqual(self.r.total,0)

    def test_process_change(self):
        self.outage()
        self.w.fg=(777,'resolve.exe')
        self.resume()
        self.assertEqual(self.r.total,39)

    def test_crash_before_ack(self):
        self.outage()
        self.r.stop()
        k=next(iter(self.r.pending))
        with patch('os.replace', side_effect=rename_except_csv):
            with self.assertRaises(OSError):
                self.r.finish(k,self.a.store,'Proj A',20,'EUR')
        w=World(tmp=self.w.tmp)
        self.assertFalse(w.app.review.pending)
        self.assertEqual(sum(s.id==k for s in w.app.sessions),1)

    def test_crash_mid_outage(self):
        self.outage(240)
        copy=GapReview(self.w.tmp)
        self.assertGreaterEqual(copy.total,236)
        self.assertLessEqual(copy.total,239)
        self.assertFalse(copy.candidates)

    def test_pause_no_retroactive(self):
        self.outage()
        self.a.pause_tracking()
        self.w.step(10)
        self.a.resume_tracking()
        self.resume()
        self.assertEqual(self.r.total,39)
        self.assertFalse(self.r.assigned)

    def test_storage_warning_and_retry(self):
        with patch('resolve_edit_tracker.review.os.replace',side_effect=OSError('full')):
            self.outage(10)
            self.assertTrue(self.r.error)
        self.outage(6)
        self.assertFalse(self.r.error)
        self.resume()
        self.assertEqual(self.r.assigned,15)

    def test_idle_away_sleep(self):
        self.outage(10)
        self.w.fg=(666,'other')
        self.w.step(60)
        self.w.t+=3600
        self.a.tick()
        self.resume()
        self.assertEqual(self.r.total,9)
        self.assertFalse(self.r.assigned)

rename=os.replace
def rename_except_csv(a,b):
    if str(a).endswith('.csv'):
        raise OSError('locked')
    return rename(a,b)
