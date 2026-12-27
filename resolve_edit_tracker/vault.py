"""Transactional session rows. Legacy JSON remains an export for the audit tools."""
from contextlib import closing,contextmanager
from datetime import date
import json, os, sqlite3, shutil, time
from pathlib import Path
from .models import Session
from .util import write_json_atomic

@contextmanager
def database(path):
    try:
        with closing(sqlite3.connect(path,timeout=1)) as db:
            db.execute("PRAGMA synchronous=FULL")
            with db:
                yield db
    except sqlite3.Error as exc:
        raise OSError("Stintory SQLite: "+str(exc)) from exc

def check(db):
    if db.execute('pragma quick_check').fetchall()!=[('ok',)]:
        raise ValueError('SQLite integrity check failed')
    rows=[]
    for key,body in db.execute('SELECT id,body FROM history ORDER BY rowid'):
        s=Session.from_json(json.loads(body))
        if key!=s.id: raise ValueError('Session identifier mismatch')
        rows.append(s)
    return rows

def insert(db,items):
    db.executemany("INSERT INTO history VALUES(?,?)",
        ((s.id,json.dumps(s.validate().to_json(),ensure_ascii=False,allow_nan=False)) for s in items))

def initialize(root,legacy):
    path=root/'history.sqlite3'
    source=root/'sessions.json'
    if not path.exists():
        temp=root/'history.migrating'
        if temp.exists(): temp.unlink()
        if source.exists():
            copy=root/('sessions-before-'+str(time.time_ns())+'.json')
            shutil.copyfile(source,copy)
            if copy.read_bytes()!=source.read_bytes(): raise OSError('Backup mismatch')
        with database(temp) as db:
            db.execute('CREATE TABLE history(id TEXT PRIMARY KEY,body TEXT NOT NULL)')
            insert(db,legacy)
        with database(temp) as db:
            if [x.to_json() for x in check(db)]!=[x.to_json() for x in legacy]:
                raise ValueError('Migration verification failed')
        os.replace(temp,path)
    with database(path) as db:
        return check(db)

def snapshot(root,manual=False):
    """Portable history backup. No live checkpoints or OS configuration."""
    directory=root/'history-backups'
    directory.mkdir(exist_ok=True)
    name=('manual-'+str(time.time_ns())) if manual else 'daily-'+date.today().isoformat()
    dest=directory/(name+'.json')
    if not dest.exists():
        with database(root/'history.sqlite3') as db:
            rows=check(db)
        write_json_atomic(dest,[s.to_json() for s in rows])
        for old in sorted(directory.glob('daily-????-??-??.json'))[:-14]:
            old.unlink()
    return dest

def load_backup(path):
    data=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(data,list): raise ValueError('Invalid backup')
    result=[]
    for d in data:
        if not isinstance(d,dict) or not {'project','id','durationSec','rate','start','end','currency'} <= d.keys():
            raise ValueError('Invalid session')
        result.append(Session.from_json(d))
    if len(set(s.id for s in result))!=len(result): raise ValueError('Duplicate IDs')
    return result
