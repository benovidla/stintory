import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_state import World
from resolve_edit_tracker import models, probe
from resolve_edit_tracker.tracking_trace import TrackingTrace


class DiagnosticTests(unittest.TestCase):
    def test_api_latency_does_not_extend_poll_period(self):
        self.assertAlmostEqual(probe.poll_delay(10, 2, 11.5), 0.5)
        self.assertEqual(probe.poll_delay(10, 2, 13), 0.25)
        self.assertEqual(probe.poll_delay(10, 3, 10), 3)

    def test_away_status_is_not_tracking_and_credit_is_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = World(tmp=tmp)
            w.step(12)
            self.assertEqual(w.app.last_tick_reason, 'credited')
            self.assertEqual(w.app.last_tick_credit, 1)
            w.fg = (222, 'other.exe')
            w.step(4)
            self.assertEqual(w.app.last_tick_reason, 'foreground_away')
            self.assertEqual(w.app.last_tick_credit, 0)
            self.assertFalse(w.app.is_actively_tracking)
            self.assertIn('switch to Resolve', w.app.status_line)

    def test_stale_status_explains_no_credit(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = World(tmp=tmp)
            w.step(12)
            w.t += 15
            w.app.tick()
            self.assertEqual(w.app.last_tick_reason, 'api_unverified')
            self.assertEqual(w.app.last_tick_credit, 0)

    def test_trace_does_not_disclose_names_or_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = World(tmp=tmp)
            w.step(12)
            trace = TrackingTrace(tmp)
            s = models.ResolveStatus(running=True, api_ok=True, project='Private Client', timeline='Secret Timeline', render_jobs=[{'id':'private-id','output':'secret.mp4','status':'Complete','milliseconds':1000,'percentage':100}], observed_at=w.t, probe_duration_ms=125)
            trace.sample(s, models.CONNECTED, 'render_sample', w.t)
            trace.tick(w.app, True, False)
            path = Path(trace.path)
            text = path.read_text()
            for private in ['Private Client','Secret Timeline','private-id','secret.mp4','Proj A','TL1']:
                self.assertNotIn(private, text)
            rows = [json.loads(line) for line in text.splitlines()]
            self.assertEqual(rows[0]['jobs'][0]['duration_sec'],1)
            self.assertEqual(rows[0]['api_ms'],125)
            self.assertTrue(rows[1]['hidden'])
            self.assertEqual(rows[1]['credited_sec'],1)
            self.assertNotEqual(trace.token('Proj A'), TrackingTrace(tmp).token('Proj A'))

    def test_trace_disk_failure_does_not_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = TrackingTrace(tmp)
            with patch('builtins.open', side_effect=OSError('disk error')):
                trace.write('tick')
            self.assertTrue(trace.failed)

    def test_tracking_only_blocks_import_without_touching_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = World(tmp=tmp)
            w.step(12)
            self.assertTrue(w.app.request_render_import())
            w.app.render_ledger.import_request = None
            w.app.render_probe_enabled = False
            self.assertFalse(w.app.request_render_import())
            self.assertIsNone(w.app.render_ledger.import_request)
            self.assertTrue(w.app.is_actively_tracking)

    def test_latency_protocol(self):
        s = models.ResolveStatus.from_dict({'probeDurationMs':230})
        self.assertEqual(s.probe_duration_ms,230)
        self.assertIsNone(models.ResolveStatus.from_dict({'probeDurationMs':True}).probe_duration_ms)
