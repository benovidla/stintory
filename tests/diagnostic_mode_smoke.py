"""Tk constructor smoke: isolation mode is applied to the actual worker creation."""
import json
import os
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from resolve_edit_tracker.app import TrackerApp
from resolve_edit_tracker import models

with tempfile.TemporaryDirectory() as tmp:
    os.environ['RET_DATA_DIR'] = tmp
    os.environ['RET_SIGNAL_DIR'] = tmp
    flag = Path(tmp) / 'tracking-only.flag'
    flag.write_text('diagnostic')
    a = TrackerApp(use_tray=False, with_resolve=True)
    assert a.monitor._on_queue is None and not a.state.render_probe_enabled
    a.state.foreground_fn = lambda: (22, 'resolve.exe')
    a.state.idle_fn = lambda: 0
    a._receive_status(models.ResolveStatus(running=True, api_ok=True, page='edit', project='Private project', timeline='Secret timeline'), models.CONNECTED)
    a.state.tick()
    a.trace.tick(a.state, True, False)
    a.quit()
    a.root.destroy()
    flag.unlink()
    a = TrackerApp(use_tray=False, with_resolve=True)
    assert a.monitor._on_queue is not None and a.state.render_probe_enabled
    a.quit()
    a.root.destroy()
    data = (Path(tmp) / 'tracking-diagnostic.jsonl').read_text()
    assert 'Private project' not in data and 'Secret timeline' not in data
    rows = [json.loads(line) for line in data.splitlines()]
    assert [row['render_probe_enabled'] for row in rows if row['event'] == 'launch'] == [False, True]
    assert any(row['event'] == 'editing_sample' for row in rows)
    assert any(row['event'] == 'tick' for row in rows)
print('DIAGNOSTIC MODE: Tk worker selection, sample/tick trace and restart flag passed.')
