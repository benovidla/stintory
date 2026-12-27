import os,json,sqlite3,tempfile,unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch,Mock
from types import SimpleNamespace
from decimal import Decimal
from resolve_edit_tracker import business as b,launch,models,vault
from resolve_edit_tracker.models import Session,Settings
from resolve_edit_tracker.store import SessionStore
from resolve_edit_tracker.dashboard import aggregate,Dashboard
from resolve_edit_tracker.journal import Journal
from resolve_edit_tracker.review import GapReview,groups,finish_many
from resolve_edit_tracker.invoice import InvoiceWindow,invoice_rows,write_invoice
from resolve_edit_tracker.app import TrackerApp
from test_state import World

class Studio(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.s=Session('A',1700000000,1700003600,3600,30,'EUR',timeline_seconds={'X':2400,'Y':1200},render_seconds=1200)
    def test_migration(self):
        p=self.root/'sessions.json'
        old=json.dumps([self.s.to_json()])
        p.write_text(old)
        st=SessionStore(str(self.root))
        self.assertEqual(st.sessions[0].earnings,30)
        self.assertEqual(next(self.root.glob('sessions-before*')).read_text(),old)
        self.assertEqual(st.db_path.read_bytes()[:6],b'SQLite')
        self.assertEqual(SessionStore(str(self.root)).sessions[0].to_json(),self.s.to_json())
    def test_snapshot_and_restore(self):
        st=SessionStore(self.root)
        st.append(self.s)
        path=vault.snapshot(self.root,True)
        st.delete([self.s.id])
        st.replace_all(vault.load_backup(path))
        self.assertEqual(SessionStore(self.root).sessions[0].duration_sec,3600)
    def test_sql_failure_rollback(self):
        st=SessionStore(self.root)
        st.append(self.s)
        with patch('resolve_edit_tracker.store.write_json_atomic',side_effect=OSError('full')):
            with self.assertRaises(OSError):st.delete([self.s.id])
        self.assertEqual(SessionStore(self.root).sessions[0].earnings,30)
    def test_corrupt_db(self):
        st=SessionStore(self.root)
        st.db_path.write_bytes(b'broken')
        with self.assertRaises(OSError):SessionStore(self.root)
        self.assertEqual(st.db_path.read_bytes(),b'broken')
    def test_render(self):
        for rate,total in [(None,30),(15,25),(0,20),(6,22)]:
            self.s.render_rate=rate
            a=Session.from_json(self.s.to_json())
            self.assertEqual(a.earnings,total)
            rows=invoice_rows([a],'A','EUR')
            self.assertEqual(sum(r[1] for r in rows),3600)
            self.assertEqual(sum(r[2] for r in rows),total)
            self.assertAlmostEqual(sum(x['EUR'] for x in aggregate([a])['A']['amounts'].values()),total)
    def test_fixed(self):
        cfg=Settings(policies={'A':dict(fixed=True,fee=600,currency='EUR')})
        a=InvoiceWindow.__new__(InvoiceWindow)
        a.state=SimpleNamespace(settings=cfg)
        a.sessions=[self.s,self.s]
        for k,v in [('project','A'),('override',''),('currency','EUR')]:
            w=Mock();w.get.return_value=v;setattr(a,k,w)
        rows=a._rows(None,None)
        self.assertEqual(rows,[(None,7200,Decimal(600))])
        with self.assertRaises(ValueError):a._rows(date.today(),None)
        path=self.root/'a.pdf'
        write_invoice(path,dict(number='1',issued='2026-12-27',due='2027-01-01',supplier='A',client='B',project='A',currency='EUR',vat='0',language='sk'),rows)
        self.assertTrue(path.read_bytes().startswith(b'%PDF'))
    def test_cached_rates(self):
        w=World(tmp=str(self.root))
        w.app.update_settings(policies={'Proj A':dict(render='half')},rate=20)
        w.step(12)
        w.app.update_settings(rate=100)
        self.assertEqual(w.app.current.render_rate,10)
        self.assertEqual(w.app.current.rate,20)
        w.app.flush_for_quit()
        self.assertEqual(World(tmp=str(self.root)).app.sessions[0].render_rate,10)
    def test_thresholds(self):
        w=World(tmp=str(self.root))
        w.step(12)
        w.app.update_settings(silentMode=True,policies={'Proj A':dict(hours=1,budget=0,alerts=True,currency='EUR')})
        w.toasts.clear()
        for v in (2700,2701,3300,3600,3700):
            w.app.current.duration_sec=v
            b.thresholds(w.app)
        self.assertEqual(len(w.toasts),3)
        self.assertFalse(any(t['play_sound'] for t in w.toasts))
    def test_disabled_start(self):
        with patch.dict(os.environ,RET_DATA_DIR=str(self.root)):
            self.assertTrue(launch.enabled())
            self.assertTrue(Settings().closeWithResolve)
            (self.root/'settings.json').write_text('{"startWithResolve":false}')
            self.assertFalse(launch.enabled())
    def test_close_policy(self):
        app=TrackerApp.__new__(TrackerApp)
        app.state=SimpleNamespace(settings=Settings(closeWithResolve=False),status=models.OFFLINE,current=None,resolve_exited=Mock())
        app.simulate=False;app.resolve_seen=True;app.resolve_gone_since=1
        app._busy=Mock(return_value=True)
        app.quit=Mock();app._quitting=True
        with patch('resolve_edit_tracker.winapi.resolve_process_running',return_value=False):
            self.assertFalse(app._watch_resolve())
            app.state.settings.closeWithResolve=True
            self.assertFalse(app._watch_resolve())
            app._busy.return_value=False
            self.assertTrue(app._watch_resolve())
        app.state.resolve_exited.assert_called_once()
        app.quit.assert_called_once()
    def test_group_gaps(self):
        st=SessionStore(self.root)
        review=GapReview(self.root)
        for t in (100,101,102,120,121,122):review.observe(1_800_000_000 + t,1,7,'owner')
        review.stop()
        g=groups(review)
        self.assertEqual(len(g),1)
        finish_many(review,g[0][-1]*2,st,'A',30,'EUR')
        self.assertEqual(sum(x.duration_sec for x in st.sessions),4)
        self.assertFalse(GapReview(self.root).pending)
    def test_log(self):
        w=World(tmp=str(self.root))
        j=Journal(w.app.store.db_path)
        w.step(12)
        for i in range(10):
            w.step();j.tick(w.app)
        w.app.pause_tracking();j.tick(w.app)
        self.assertEqual(len(j.rows()),1)
        self.assertEqual(j.rows()[0][2],'Proj A')
    def test_date(self):
        self.assertEqual(b.period(2,today=date(2026,12,27))[0],date(2026,12,21))
        with self.assertRaises(ValueError):b.period(5,'2026-12-11','2026-11-11')
    def test_cards(self):
        w=World(tmp=str(self.root))
        w.app.store.append(self.s)
        d=Dashboard.__new__(Dashboard)
        d.projects=aggregate(w.app.sessions);d.selected='A';d.state=w.app
        d.metrics={k:Mock() for k in ('project','earn','today','week')}
        d.sub={k:Mock() for k in d.metrics}
        d._cards()
        self.assertEqual(d.metrics['earn'].config.call_args.kwargs['text'],'30.00 EUR')
    def test_native_start_without_probe(self):
        w=World(tmp=str(self.root))
        w.app.native_active=True
        for i in range(10):
            w.t+=1
            w.app.tick()
        self.assertEqual(w.app.review.total,9)
        self.assertFalse(w.app.sessions)
        w.app.pause_tracking()
        w.t+=1;w.app.tick()
        self.assertEqual(w.app.review.total,9)
    def test_switch_both_ways(self):
        (self.root/'pythonw.exe').touch()
        s=SimpleNamespace(settings=Settings(),mode_change=Mock(),allow_launch=True)
        with patch.object(launch,'__file__',str(self.root/'resolve_edit_tracker'/'launch.py')),patch('sys.platform','win32'),patch('sys.executable',str(self.root/'python.exe')),patch.dict(os.environ,WINDIR=str(self.root)),patch.object(launch.winapi,'autostart_set',side_effect=lambda enabled,cmd:enabled) as fn:
            for resident in [True,False]:
                launch.switch(s,resident)
                s.mode_change.assert_called_with(resident)
                self.assertEqual((self.root/'launch-mode.txt').read_text().strip(),'resident' if resident else 'linked')
            self.assertEqual(fn.call_count,2)
    def test_explicit_close_user_busy(self):
        app=TrackerApp.__new__(TrackerApp)
        app.root=Mock()
        app.root.grab_current.return_value=None
        app.root.winfo_children.return_value=[]
        app.popup=SimpleNamespace(visible=True)
        app._last_control=80
        with patch('resolve_edit_tracker.app.time.monotonic',return_value=90):
            self.assertTrue(app._busy())
            self.assertFalse(app._busy(ignore_focus=True))
    def test_private_project_blocks_fallback(self):
        w=World(tmp=str(self.root))
        w.app.native_active=True
        w.app.set_project_ignored('Personal')
        for _ in range(15):
            w.t+=1;w.app.tick()
        self.assertFalse(w.app.review.pending)
    def test_no_double_on_rerun(self):
        w=World(tmp=str(self.root))
        w.step(25)
        w.app.flush_for_quit()
        st=SessionStore(self.root)
        st.save_current(st.sessions[0])
        copy=World(tmp=str(self.root))
        self.assertEqual(len(copy.app.sessions),1)
    def test_timeline_specific_render(self):
        self.s.render_rate=0
        self.s.timeline_render={'Y':1200}
        money=aggregate([Session.from_json(self.s.to_json())])['A']['amounts']
        self.assertEqual(money['X']['EUR'],20)
        self.assertEqual(money['Y']['EUR'],0)
