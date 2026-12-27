import tempfile
import unittest
from pathlib import Path
from resolve_edit_tracker.models import Session
from resolve_edit_tracker.store import SessionStore
from scripts.audit_tracking import assess

class TrackingAuditTests(unittest.TestCase):
    def test_clean_history_returns_no_errors_and_does_not_modify_files(self):
        with tempfile.TemporaryDirectory() as d:
            st=SessionStore(d)
            st.append(Session('Project',1_800_000_000,1_800_000_060,60,25,'EUR',
                              page_seconds={'edit':60},timeline_seconds={'Main':60}))
            file=Path(st.sessions_path);before=file.read_bytes()
            lines,warnings,errors=assess(d)
            self.assertFalse(warnings)
            self.assertEqual(errors,0)
            self.assertEqual(file.read_bytes(),before)

    def test_corrupt_checkpoint_is_never_renamed_or_deleted(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'current.json'
            p.write_text('broken checkpoint', encoding='utf-8')
            _, warnings, errors = assess(d)
            self.assertGreater(errors, 0)
            self.assertTrue(warnings)
            self.assertEqual(p.read_text(encoding='utf-8'), 'broken checkpoint')
            self.assertFalse(list(Path(d).glob('current.json.corrupt-*')))

    def test_unverified_interval_is_explicitly_reported(self):
        with tempfile.TemporaryDirectory() as d:
            st=SessionStore(d)
            st.append(Session('Project',1_800_000_000,1_800_000_100,60,25,'EUR',
                              note='(untracked: Resolve data unavailable ~40s)',
                              page_seconds={'edit':60},timeline_seconds={'Main':60}))
            _,warnings,errors=assess(d)
            self.assertEqual(errors,0)
            self.assertTrue(any('API interruption' in w for w in warnings))

    def test_incorrect_duration_is_flagged_not_fixed(self):
        with tempfile.TemporaryDirectory() as d:
            st=SessionStore(d)
            st.append(Session('Project',1_800_000_000,1_800_000_015,60,25,'EUR',
                              page_seconds={'edit':30},timeline_seconds={'Main':60}))
            contents=Path(st.sessions_path).read_bytes()
            _,warnings,errors=assess(d)
            self.assertGreaterEqual(errors,2)
            self.assertEqual(Path(st.sessions_path).read_bytes(),contents)

if __name__=='__main__':unittest.main()
