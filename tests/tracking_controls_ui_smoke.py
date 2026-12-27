"""Run under xvfb-run. Tests real Tk widgets with a disposable data directory."""
import os
import sys
import tempfile
os.environ['RET_DATA_DIR'] = tempfile.mkdtemp(prefix='stintory-controls-ui-')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from resolve_edit_tracker.app import TrackerApp
from resolve_edit_tracker.models import CONNECTED, ResolveStatus

app = TrackerApp(simulate=True, use_tray=False)
try:
    app.popup.show()
    app.root.update_idletasks()
    app.state.handle(ResolveStatus(running=True, api_ok=True, project='Personal Cut',
                                   timeline='Main', page='edit'), CONNECTED)
    app.popup.refresh()
    assert not app.popup.pause.instate(['disabled'])
    assert not app.popup.ignore_button.instate(['disabled'])
    app.state.pause_tracking()
    app.popup.refresh()
    assert 'Resume' in app.popup.pause.cget('text') or 'Pokračovať' in app.popup.pause.cget('text')
    app.state.resume_tracking()
    app.state.set_project_ignored('Personal Cut', True)
    app.popup.refresh()
    assert app.state.current_project_ignored
    app.settings_win.show()
    app.root.update_idletasks()
    assert app.settings_win.ignored_list.get(0) == 'Personal Cut'
    app.settings_win.ignored_list.selection_set(0)
    app.settings_win._remove_ignored()
    assert not app.state.is_ignored('Personal Cut')
    app.settings_win._close()
    app.popup.compact()
    app.root.update_idletasks()
    assert not app.popup.mini_ignore.instate(['disabled'])
    app.state.pause_tracking()
    app.popup.refresh()
    assert not app.popup.mini_pause.instate(['disabled'])
    print('PASS: UI pause, ignored project button, settings management, mini timer')
finally:
    app.quit()
    try: app.root.destroy()
    except Exception: pass
