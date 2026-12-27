"""All upgrade/migration checks run against temporary *synthetic* user history."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import preserve_user_data as guard
from resolve_edit_tracker.store import SessionStore
from resolve_edit_tracker.models import Session


class UpgradePreservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.data = self.home / 'Roaming' / 'ResolveEditTracker'
        self.data.mkdir(parents=True)
        self.session = Session('Prior client project', 1_800_000_000.0, 1_800_000_600.0,
                               600, 75, 'EUR', note='Existing session must remain')
        store = SessionStore(str(self.data))
        store.append(self.session)
        store.save_current(Session('Active unfinished timeline',1_800_001_000,1_800_001_030,30,80,'EUR'))
        (self.data / 'settings.json').write_text(json.dumps({'theme':'Steel','language':'sk','rate':75}),encoding='utf-8')
        (self.data / 'debug.log').write_text('old log',encoding='utf-8')
        (self.data / 'other').mkdir()
        (self.data / 'other' / 'keep.txt').write_text('never erase',encoding='utf-8')
        self.original = {p.relative_to(self.data):p.read_bytes() for p in self.data.rglob('*') if p.is_file()}

    def _assert_original_unchanged(self):
        after = {p.relative_to(self.data):p.read_bytes() for p in self.data.rglob('*') if p.is_file()}
        self.assertEqual(after,self.original)

    def test_windows_data_location_compatible_with_published_version(self):
        self.assertEqual(guard.data_location('windows',environ={'APPDATA':str(self.home / 'Roaming')}),self.data)
        self.assertEqual(guard.data_location('windows',environ={'APPDATA':str(self.home), 'RET_DATA_DIR':str(self.data)}),self.data)

    def test_reinstall_snapshot_preserves_all_and_app_can_read_history(self):
        target, backup = guard.prepare_upgrade('windows',environ={'APPDATA':str(self.home / 'Roaming')})
        self.assertEqual(target,self.data)
        self.assertTrue(backup.is_dir())
        for relative, content in self.original.items():
            self.assertEqual((backup / relative).read_bytes(),content)
        manifest=json.loads((backup/'BACKUP-MANIFEST.json').read_text(encoding='utf-8'))
        self.assertEqual(len(manifest['files']),len(self.original))
        self.assertEqual(len(SessionStore(str(self.data)).sessions),1)
        self.assertEqual(SessionStore(str(self.data)).sessions[0].project,'Prior client project')
        self._assert_original_unchanged()

    def test_repeated_installations_make_separate_backups_and_never_replace_data(self):
        first=guard.backup_existing(self.data)
        second=guard.backup_existing(self.data)
        self.assertNotEqual(first,second)
        self.assertEqual((first/'sessions.json').read_bytes(),(second/'sessions.json').read_bytes())
        self._assert_original_unchanged()

    def test_existing_corrupt_history_is_preserved_and_blocks_upgrade(self):
        (self.data/'sessions.json').write_bytes(b'{invalid but important')
        with self.assertRaises(guard.DataSafetyError):
            guard.prepare_upgrade('windows',environ={'APPDATA':str(self.home / 'Roaming')})
        self.assertEqual((self.data/'sessions.json').read_bytes(),b'{invalid but important')
        backups=list((self.data.parent/'ResolveEditTracker-backups').glob('*/sessions.json'))
        self.assertEqual(len(backups),1)
        self.assertEqual(backups[0].read_bytes(),b'{invalid but important')

    def test_backup_copy_failure_cancels_install_preserving_original(self):
        with patch.object(guard.shutil,'copy2',side_effect=OSError('storage full')):
            with self.assertRaises(OSError):guard.backup_existing(self.data)
        self._assert_original_unchanged()
        self.assertFalse(list((self.data.parent/'ResolveEditTracker-backups').glob('*/BACKUP-MANIFEST.json')))

    def test_no_existing_data_does_not_create_user_history(self):
        target = self.home/'Roaming'/'fresh'
        self.assertIsNone(guard.backup_existing(target))
        self.assertFalse(target.exists())

    def test_mac_location_and_legacy_migration_target(self):
        old=guard.legacy_mac_location(self.home)
        old.mkdir(parents=True)
        (old/'sessions.json').write_text('[]',encoding='utf-8')
        target,snapshot=guard.prepare_upgrade('macos',environ={'APPDATA':'not-relevant'},home=self.home)
        self.assertEqual(target,old)
        self.assertTrue((snapshot/'sessions.json').exists())
        self.assertTrue(old.exists())

    def test_mac_two_histories_refuses_to_merge_or_erase(self):
        old=guard.legacy_mac_location(self.home)
        old.mkdir(parents=True)
        (old/'sessions.json').write_text('[]',encoding='utf-8')
        new=guard.data_location('macos',environ={},home=self.home)
        new.mkdir(parents=True)
        (new/'sessions.json').write_text('[{"special":true}]',encoding='utf-8')
        with self.assertRaises(guard.DataSafetyError):
            guard.prepare_upgrade('macos',environ={'APPDATA':'irrelevant'},home=self.home)
        self.assertEqual((old/'sessions.json').read_text(),'[]')
        self.assertIn('special',(new/'sessions.json').read_text())

    def test_macos_legacy_move_preserves_every_file_after_backup(self):
        from scripts import install_mac
        old=guard.legacy_mac_location(self.home)
        old.mkdir(parents=True)
        (old/'sessions.json').write_text('[]',encoding='utf-8')
        (old/'settings.json').write_text('{"theme":"Steel"}',encoding='utf-8')
        _, snapshot = guard.prepare_upgrade('macos',environ={'APPDATA':'ignored'},home=self.home)
        new=guard.data_location('macos',environ={},home=self.home)
        with patch.object(install_mac, 'HOME', self.home), patch.object(install_mac, 'DATA', new):
            install_mac.migrate_legacy()
        self.assertFalse(old.exists())
        self.assertEqual((new/'sessions.json').read_text(),'[]')
        self.assertEqual((new/'settings.json').read_text(),'{"theme":"Steel"}')
        self.assertEqual((snapshot/'sessions.json').read_text(),'[]')

    def test_installer_scripts_run_upgrade_preflight_before_changes(self):
        scripts_root = Path(__file__).resolve().parents[1]
        win = (scripts_root/'setup.bat').read_text()
        self.assertLess(win.index('preserve_user_data.py'),win.index('python -m pip install'))
        self.assertLess(win.index('preserve_user_data.py'),win.index('setup_linked.py'))
        self.assertIn('preserve_user_data.py', (scripts_root/'REPAIR-LINKED.bat').read_text())
        mac = (scripts_root/'setup_mac.command').read_text()
        self.assertLess(mac.index('preserve_user_data.py'),mac.index('-m venv'))
        self.assertLess(mac.index('preserve_user_data.py'),mac.index('scripts/install_mac.py'))

    def test_data_folders_are_never_part_of_archive_source_allowlist(self):
        from scripts.package_sources import allowed
        for name in ('sessions.json','current.json','settings.json','user-backups/sessions.json','data/sessions.json'):
            self.assertFalse(allowed(Path(name)))
        self.assertTrue(allowed(Path('scripts/preserve_user_data.py')))


if __name__ == '__main__':
    unittest.main()
