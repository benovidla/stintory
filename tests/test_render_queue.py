import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from resolve_edit_tracker import models, probe
from resolve_edit_tracker.dashboard import aggregate, attach_render_jobs
from resolve_edit_tracker.models import Session
from resolve_edit_tracker.render_jobs import RenderLedger, duration_seconds
from resolve_edit_tracker.monitor import ResolveMonitor
from test_state import World


def job(id='A', status='Complete', ms=62345, pct=100, **extra):
    return dict(id=id,timeline='Main',output='film.mp4',status=status,milliseconds=ms,percentage=pct,**extra)


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.ledger=RenderLedger(self.tmp.name)

    def send(self,jobs,now=3,allowed=True,project='Film',uid='p1'):
        self.ledger.observe(project,uid,jobs,allowed,1800000000+now)

    def test_direct_duration_independent_of_elapsed_wall_time_and_dedup(self):
        self.send([job(status='Rendering',pct=50,ms=0)])
        self.send([job()],6)
        self.assertEqual(self.ledger.totals(),{'Film':62.345})
        self.send([job()],9)
        self.ledger=RenderLedger(self.tmp.name);self.send([job()],12)
        self.assertEqual(len(self.ledger.records),1)
        self.assertEqual(self.ledger.totals(),{'Film':62.345})

    def test_localized_completion(self):
        self.send([job(status='In corso',pct=25)])
        self.send([job(status='Concluso')],6)
        self.assertEqual(self.ledger.totals(),{'Film':62.345})

    def test_existing_completed_only_on_explicit_import(self):
        self.send([job()]);self.assertEqual(self.ledger.records,{})
        self.ledger.request_import('Film',1800000004)
        self.send([job()],6);self.send([job()],9)
        self.assertEqual(self.ledger.totals(),{'Film':62.345})

    def test_new_fast_job_without_running_sample(self):
        self.send([]);self.send([job()],6)
        self.assertEqual(self.ledger.totals(),{'Film':62.345})

    def test_queue_job_after_restart_with_pending(self):
        self.send([job(status='Ready',pct=0,ms=None)])
        self.ledger=RenderLedger(self.tmp.name)
        self.send([job()],99)
        self.assertEqual(self.ledger.totals(),{'Film':62.345})

    def test_no_fake_elapsed_eta_or_invalid_time(self):
        self.send([job(status='Rendering',pct=33,ms=None)])
        for val in [None,False,-5,0,float('nan'),float('inf'),'01:00:10',{}]:
            self.send([job(ms=val)],6)
            self.assertEqual(self.ledger.records,{})
        self.send([job(ms=2000)],9)
        self.assertEqual(self.ledger.totals(),{'Film':2.0})
        self.assertIsNone(duration_seconds(True))

    def test_error_and_cancelled_not_completed(self):
        self.send([job(status='Rendering',pct=33)])
        self.send([job(status='Cancelled')],6)
        self.ledger.request_import('Film',1800000007)
        self.send([job(status='Concluso',error=True)],9)
        self.assertEqual(self.ledger.records,{})

    def test_pause_blocks_pending_and_no_retroactive_result(self):
        self.send([job(status='Rendering',pct=33)])
        self.ledger.exclude()
        self.send([job()],6,allowed=False)
        self.ledger=RenderLedger(self.tmp.name)
        self.ledger.request_import('Film',1800000008)
        self.send([job()],9)
        self.assertEqual(self.ledger.records,{})
        self.send([job(),job(id='B')],12)
        self.assertEqual(self.ledger.totals(),{'Film':62.345})

    def test_project_switch_and_job_identity(self):
        self.send([job(status='Ready',pct=0)])
        self.send([job(id='B',status='Rendering',pct=42)],6,project='Other',uid='p2')
        self.send([job(id='B',ms=1000)],9,project='Other',uid='p2')
        self.send([job()],12)
        self.send([job()],15,uid=None)  # temporary lack of project UUID doesn't duplicate same unique job
        self.assertEqual(self.ledger.totals(),{'Film':62.345,'Other':1.0})

    def test_gap_does_not_import_unknown_historical_job(self):
        self.send([]);self.ledger.interrupt();self.send([job()],99)
        self.assertEqual(self.ledger.records,{})

    def test_atomic_save_error_preserves_old_file_and_memory(self):
        self.send([]);self.send([job()],6)
        data=(self.path/'render_jobs.json').read_bytes()
        with patch('resolve_edit_tracker.render_jobs.write_json_atomic',side_effect=OSError('full')):
            self.send([job(),job(id='B')],9)
        self.assertEqual((self.path/'render_jobs.json').read_bytes(),data)
        self.assertEqual(len(self.ledger.records),1)
        self.assertTrue(self.ledger.error)

    def test_corrupt_ledger_does_not_overwrite(self):
        p=self.path/'render_jobs.json';p.write_text('{bad')
        self.ledger=RenderLedger(self.tmp.name)
        self.send([job(status='Rendering',pct=20)]);self.send([job()],6)
        self.assertEqual(p.read_text(),'{bad');self.assertTrue(self.ledger.error)

    def test_separate_from_existing_history_and_billing(self):
        s=Session('Film',1800000000,1800000060,60,60,'EUR',render_seconds=10)
        self.send([job(status='Rendering',pct=20)]);self.send([job(ms=120000)],6)
        p=attach_render_jobs(aggregate([s]),self.ledger.records.values())['Film']
        self.assertEqual(p['total'],60);self.assertEqual(p['earnings']['EUR'],1)
        self.assertEqual(p['render'],10);self.assertEqual(p['queue_render'],120)

    def test_queue_only_does_not_change_editing_state_and_works_away(self):
        w=World(tmp=self.tmp.name);w.step(12);w.fg=(2,'chrome.exe')
        before=w.app.current.duration_sec
        for row in [job(status='Rendering',pct=20),job(ms=120000)]:
            s=models.ResolveStatus(running=True,api_ok=True,project='Proj A',render_jobs=[row],observed_at=w.t)
            w.app.handle_render_queue(s,models.CONNECTED)
        self.assertEqual(w.app.current.duration_sec,before)
        self.assertEqual(w.app.status.page,'edit');self.assertEqual(w.app.render_ledger.totals(),{'Proj A':120.0})
        w.app.pause_tracking()
        s.render_jobs=[job(id='B',status='Rendering',pct=20)];w.app.handle_render_queue(s,models.CONNECTED)
        w.app.resume_tracking();s.render_jobs=[job(id='B')];w.app.handle_render_queue(s,models.CONNECTED)
        self.assertEqual(w.app.render_ledger.totals(),{'Proj A':120.0})

    def test_stale_and_unhealthy_queue_sample_rejected(self):
        w=World(tmp=self.tmp.name);w.step(12)
        w.app.handle_render_queue(models.ResolveStatus(running=True,api_ok=True,project='Proj A',render_jobs=[job(status='Rendering',pct=20)],observed_at=w.t-99),models.CONNECTED)
        self.assertFalse(w.app.render_ledger.pending)
        w.app.handle_render_queue(models.ResolveStatus(running=True,api_ok=True,project='Proj A',render_jobs=[job(status='Rendering',pct=20)]),models.api_unavailable('failure'))
        self.assertFalse(w.app.render_ledger.pending)

    def test_read_only_probe_output(self):
        project=NS(GetName=lambda:'Film',GetUniqueId=lambda:'P',GetRenderJobList=lambda:[{'JobId':'one','TimelineName':'Main','OutputFilename':'C:\\private\\film.mp4','TargetDir':'C:\\private'}],GetRenderJobStatus=lambda _:dict(JobStatus='Complete',CompletionPercentage=100,TimeTakenToRenderInMs=12345))
        r=NS(GetProjectManager=lambda:NS(GetCurrentProject=lambda:project))
        with patch.object(probe,'_queue_backoff_until',0):
            s=models.ResolveStatus.from_dict(probe.queue_snapshot(r))
        self.assertEqual(s.project_id,'P');self.assertEqual(s.render_jobs[0]['output'],'film.mp4');self.assertEqual(s.render_jobs[0]['milliseconds'],12345)
        self.assertNotIn('private',json.dumps(s.render_jobs));self.assertEqual(s.render_jobs[0]['percentage'],100)
        self.assertIsNone(s.timeline)

    def test_queue_worker_has_distinct_command(self):
        m=ResolveMonitor(lambda *_:None,queue_only=True)
        self.assertIn('--render-queue',m._command()[0])
        self.assertNotIn('--render-queue',ResolveMonitor(lambda *_:None)._command()[0])

if __name__=='__main__':unittest.main()
