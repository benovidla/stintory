"""Non-billable transition log. Never infer work from the span between app launches."""
from .vault import database
import uuid
class Journal:
    def __init__(self,path):
        self.path=path
        self.error=False
        self.live=None
        self.saved=0
        with database(path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,start REAL,end REAL,project TEXT,kind TEXT)')
    def flush(self):
        if not self.live:return
        try:
            with database(self.path) as db:
                db.execute('INSERT OR REPLACE INTO events VALUES(?,?,?,?,?)',self.live)
            self.saved=self.live[2]
            self.error=False
        except OSError:self.error=True
    def tick(self,s):
        now=s.last_tick
        kind=s.last_tick_reason
        name=s.current.project if s.current else ''
        if s.settings.trackingPaused or s.current_project_ignored or (not s.status.running and not s.review.live and not getattr(s,"native_active",False)):
            self.flush()
            self.live=None
            return
        if s.review.live:kind,name='Windows',''
        elif kind=='credited':kind='Render' if s.status.rendering else (s.status.page or 'Resolve')
        elif s.connection.kind in ('apiUnavailable','probeUnavailable') or kind=='api_unverified':
            kind,name='API gap',''
        if self.live and self.live[3:]==[name,kind] and 0<=now-self.live[2]<3:
            self.live[2]=now
            if now-self.saved>=30:self.flush()
        else:
            self.flush()
            self.live=[str(uuid.uuid4()),now,now,name,kind]
            self.saved=now
    def rows(self):
        self.flush()
        with database(self.path) as db:
            return db.execute('SELECT start,end,project,kind FROM events ORDER BY start').fetchall()
