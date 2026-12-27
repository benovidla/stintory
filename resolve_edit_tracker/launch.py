import os,subprocess,sys
from pathlib import Path
from . import winapi
from .util import data_dir,read_json

def enabled():
    path=Path(data_dir())/'settings.json'
    if not path.exists():return True
    cfg=read_json(path)
    return isinstance(cfg,dict) and cfg.get('startWithResolve',True) is True

def switch(state,resident):
    if sys.platform!='win32' or not getattr(state,'allow_launch',False):
        raise OSError('Windows only')
    root=Path(__file__).resolve().parents[1]
    mode=root/'launch-mode.txt'
    temp=root/'launch-mode.tmp'
    exe=Path(sys.executable).with_name('pythonw.exe')
    if not exe.is_file():raise OSError(str(exe))
    if resident:(root/'resident-python.txt').write_text(str(exe)+'\n',encoding='utf-16')
    command=subprocess.list2cmdline([str(Path(os.environ['WINDIR'])/'System32'/'wscript.exe'),str(root/'launch_resident.vbs')])
    temp.write_text(('resident' if resident else 'linked')+'\n',encoding='ascii')
    if winapi.autostart_set(resident,command)!=resident:
        raise OSError('Windows login setting failed')
    try:os.replace(temp,mode)
    except OSError:
        winapi.autostart_set(not resident,command)
        raise
    state.settings.launchAtLogin=resident
    state.mode_change(resident)
