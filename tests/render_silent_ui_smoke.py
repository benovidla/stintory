"""Tk GUI integration smoke for visible rendering and silent-mode controls."""
import tempfile, os, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from unittest.mock import patch
from resolve_edit_tracker.app import TrackerApp
from resolve_edit_tracker.models import Session

with tempfile.TemporaryDirectory() as d:
    os.environ['RET_DATA_DIR']=d
    os.environ['RET_SIGNAL_DIR']=d
    app=TrackerApp(simulate=False,offline=True,use_tray=False)
    now=app.state.clock()
    app.state.store.append(Session('Film',now-200,now-100,100,35,'EUR',
                                   page_seconds={'deliver':70,'edit':30},
                                   timeline_seconds={'Main':100},render_seconds=55))
    app.state.render_ledger.observe('Film','film',[{'id':'one','status':'Rendering','percentage':20,'output':'Final.mp4','timeline':'Main'}],True,now)
    app.state.render_ledger.observe('Film','film',[{'id':'one','status':'Complete','percentage':100,'milliseconds':77000,'output':'Final.mp4','timeline':'Main'}],True,now+3)
    app.state._rebuild_stats(force=True)
    app.popup.show()
    app.root.update()
    app.popup.refresh()
    app.root.update()
    assert app.popup.detail_render.cget('text')!=''
    assert '0:01:17' in app.popup.detail_render.cget('text'),app.popup.detail_render.cget('text')
    assert app.popup.silent_button.cget('text')
    assert app.popup.import_renders.winfo_exists()
    assert any('Final.mp4' in app.popup.tree.item(i,'text') for i in app.popup.tree.get_children(app.popup._rows['Film']))
    with patch.object(app.toast,'show') as show,patch('resolve_edit_tracker.app.winapi.play_sound') as audio:
        app.popup._toggle_silent()
        assert app.state.settings.silentMode
        assert 'On' in app.popup.silent_button.cget('text')
        app._show_toast(title='Test',subtitle='A',play_sound=True,sound_name='ding')
        assert show.call_args.kwargs['play_sound'] is False
        app._preview_sound('ding')
        audio.assert_not_called()
        app.popup._toggle_silent()
        assert not app.state.settings.silentMode
        app._show_toast(title='Test',subtitle='A',play_sound=True,sound_name='ding')
        assert show.call_args.kwargs['play_sound'] is True
        app._preview_sound('ding')
        audio.assert_called_once()
    app.popup.compact()
    app.root.update()
    assert app.popup.mini_silent.winfo_exists()
    app.popup.mini_silent.invoke()
    assert app.state.settings.silentMode
    app.popup.show()
    app.popup.hide()
    app.root.update()
    assert app.state.store.sessions[0].render_seconds==55
    app.quit()
    app.root.destroy()
print('GUI smoke passed: render project rows + silent main/mini + audio suppression and persistence')
