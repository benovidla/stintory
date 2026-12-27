import io, json, threading, unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from resolve_edit_tracker import probe, monitor

class Recovery(unittest.TestCase):
    def test_fast_reconnect(self):
        vendor = NS(scriptapp=Mock(return_value="new"))
        with patch.object(probe, 'snapshot', side_effect=[RuntimeError(),{"project":"new"}]), patch.object(probe.time,'sleep'):
            self.assertEqual(probe.read_editing(vendor,"old"),("new",{"project":"new"}))

    def test_both_reads_fail(self):
        with patch.object(probe, 'snapshot', side_effect=RuntimeError()), patch.object(probe.time,'sleep'):
            with self.assertRaises(RuntimeError):
                probe.read_editing(Mock(),"old")

    def test_queue_stays_separate(self):
        edits, jobs = [], []
        m=monitor.ResolveMonitor(lambda s,c: edits.append(s.project),on_queue=lambda s,c: jobs.append(c.kind))
        self.assertIn('--combined',m._command()[0])
        packets=[dict(running=True,apiOk=True,project='A'),dict(channel='queue_start'),dict(channel='queue',running=True,apiOk=False)]
        stream=io.BytesIO(b''.join((json.dumps(x)+'\n').encode() for x in packets))
        m._read_stdout(NS(stdout=stream),threading.Event())
        self.assertEqual(edits,['A'])
        self.assertEqual(jobs,['apiUnavailable'])
        self.assertFalse(m._queue_busy)
        self.assertEqual(m._last_status.project,'A')

    def test_serial_order_and_cadence(self):
        vendor=NS(scriptapp=Mock(return_value=object()))
        events=[]
        def emit(packet):
            events.append(packet.get('channel','edit'))
            if events.count('edit')==3: raise KeyboardInterrupt
        with patch.object(probe,'resolve_running',return_value=True),patch.object(probe,'setup_env',return_value=(vendor,None)),patch.object(probe,'snapshot',return_value=dict(project='A',page='edit')),patch.object(probe,'queue_snapshot',side_effect=RuntimeError()),patch.object(probe,'emit',emit),patch.object(probe.time,'sleep'):
            with self.assertRaises(KeyboardInterrupt): probe.main(combined=True)
        self.assertEqual(events,['edit','queue_start','queue','edit','edit'])
        vendor.scriptapp.assert_called_once()

    def test_no_render_flag_in_isolation_mode(self):
        self.assertNotIn('--combined',monitor.ResolveMonitor(Mock())._command()[0])
