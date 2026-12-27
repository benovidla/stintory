import os
import plistlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from scripts import install_mac as mac
from scripts.package_sources import pack, VERSION
from resolve_edit_tracker.models import Settings
from resolve_edit_tracker.store import SessionStore


class Distribution(unittest.TestCase):
    def test_empty_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(SessionStore(tmp).sessions)
            settings = Settings.from_json({})
            self.assertEqual(settings.rate, 0)
            self.assertFalse(settings.projectRates or settings.policies)
            self.assertEqual(Settings.from_json({'rate': 37}).rate, 37)

    def test_both_installers(self):
        with tempfile.TemporaryDirectory() as tmp:
            for platform in ('Windows', 'macOS'):
                with zipfile.ZipFile(pack(Path(tmp), platform)) as z:
                    self.assertEqual([x for x in z.namelist() if x.endswith('.json')],
                                     ['Stintory/resolve_edit_tracker/assets/translations.json'])
                    for n in z.namelist():
                        self.assertFalse(n.endswith(('.sqlite3','.log','.csv','.pdf','.jsonl','.db','.pyc')))
                        if n.endswith('.command'):
                            self.assertTrue(z.getinfo(n).external_attr >> 16 & 0o111)
                        if n.endswith(('.py','.pyw')):
                            compile(z.read(n), n, 'exec')

    @unittest.skipIf(os.name == 'nt', 'POSIX bundle launcher')
    def test_mac_launchers(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(mac, 'APPS', Path(tmp)):
            for linked in (True, False):
                app = mac.bundle('Test ' + str(linked), ['/test path/python', 'run_tracker.py'], linked)
                info = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
                self.assertEqual(info['CFBundleVersion'], VERSION)
                exe = app / 'Contents/MacOS/launch'
                self.assertTrue(os.access(exe, os.X_OK))
                self.assertEqual('open -a "DaVinci Resolve"' in exe.read_text(), linked)
