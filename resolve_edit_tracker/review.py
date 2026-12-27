"""One fixed-size atomic checkpoint per foreground interval. No window titles."""
import csv
import math
import os
import uuid
from pathlib import Path
from datetime import datetime, timezone
from .models import Session

class GapReview:
    def __init__(self, directory):
        self.root = Path(directory) / 'foreground-review'
        self.path = self.root / 'empty'
        self.previous = self.live = None
        self.pending = {}
        self.dirty = set()
        self.candidates = {}
        self.total = self.assigned = 0.
        self.invalid = False
        self.retry_at = 0
        try:
            self.root.mkdir(exist_ok=True)
            for path in self.root.glob('*.csv'):
                try:
                    key = str(uuid.UUID(path.stem)).upper()
                    with path.open(encoding='utf-8-sig', newline='') as stream:
                        header, values = list(csv.reader(stream, delimiter=';'))
                    start,end,owner = float(values[3]),float(values[4]),values[5]
                    if (path.stem != key or not 0 < start < end or
                            not math.isfinite(end) or float(values[2]) != round(end-start,3) or header[0] != 'Local start'):
                        raise ValueError()
                    datetime.fromtimestamp(start)
                    datetime.fromtimestamp(end)
                    self.pending[key] = [start,end,owner]
                    self.total += end-start
                except (OSError,ValueError,IndexError,OverflowError,csv.Error):
                    self.invalid = True
        except OSError:
            self.invalid = True
        self.failed = False

    @property
    def error(self):
        return self.invalid or self.failed

    def flush(self):
        for key in list(self.dirty):
            start,end,owner = self.pending[key]
            path = self.root / (key+'.csv')
            temp = path.with_suffix('.tmp')
            try:
                self.root.mkdir(exist_ok=True)
                with temp.open('w', newline='', encoding='utf-8-sig') as f:
                    out = csv.writer(f, delimiter=';')
                    out.writerow(['Local start','Local end','Seconds','Start epoch','End epoch','Session ID'])
                    out.writerow([datetime.fromtimestamp(x, timezone.utc).astimezone().isoformat(timespec='seconds')
                                  for x in (start,end)] + [round(end-start,3),start,end,owner])
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(temp,path)
                self.dirty.remove(key)
            except OSError:
                self.failed = True
                return
        self.failed = False

    def stop(self):
        self.previous = self.live = None
        self.flush()

    def observe(self, now, dt, pid, owner='', proof=False):
        old = self.previous
        if not pid or not old or old[:3] != (pid,owner,proof) or not 0 < dt < 3 or abs(now-old[3]-dt) > .01:
            if self.live:
                self.stop()
            self.previous = (pid,owner,proof,now) if pid else None
        else:
            self.previous = (pid,owner,proof,now)
            if not self.live:
                self.live = str(uuid.uuid4()).upper()
                self.path = self.root / (self.live+'.csv')
                self.pending[self.live] = [old[3],now,owner]
                if proof:
                    self.candidates[self.live] = pid
                self.retry_at = now
            self.pending[self.live][1] = now
            self.dirty.add(self.live)
            self.total += now-old[3]
        if self.dirty and now >= self.retry_at:
            self.flush()
            self.retry_at = now+3

    def finish(self, key, store, project=None, rate=None, currency=None, automatic=False):
        if key == self.live:
            raise ValueError('Interval is still running')
        start,end,_ = self.pending[key]
        self.flush()
        if key in self.dirty:
            raise OSError('Cannot save interval')
        if project:
            # Append idempotently before retiring the interval. A crash between
            # these operations is handled by recovering the same ID at startup.
            store.append(Session(project,start,end,end-start,rate,currency,
                                 note='Windows · ' + ('auto-matched' if automatic else 'confirmed manually'),
                                 manual=not automatic,id=key))
        self._retire(key, bool(project))

    def _retire(self,key,saved):
        start,end,_ = self.pending[key]
        path = self.root / (key+'.csv')
        os.replace(path,path.with_suffix('.saved' if saved else '.skipped'))
        self.total = max(0., self.total-(end-start))
        del self.pending[key]
        self.candidates.pop(key,None)

    def recover(self, store):
        saved = {s.id for s in store.sessions}
        for key in saved.intersection(self.pending):
            try:
                self._retire(key,True)
            except OSError:
                self.invalid = True

def groups(review):
    """Offer adjacent observations together, never add silence between rows."""
    out=[]
    for key,(a,b,owner) in sorted(review.pending.items(),key=lambda x:x[1][0]):
        if key==review.live:continue
        if not out or not owner or out[-1][2]!=owner or not 0<=a-out[-1][1]<=120 or datetime.fromtimestamp(a).date()!=datetime.fromtimestamp(out[-1][0]).date():
            out.append([a,b,owner,[]])
        out[-1][1]=b
        out[-1][3].append(key)
    return out

def finish_many(review,keys,store,project,rate,currency):
    keys=list(dict.fromkeys(keys))
    if not keys or any(k not in review.pending or k==review.live for k in keys):
        raise ValueError('Selection changed')
    review.flush()
    if any(k in review.dirty for k in keys):raise OSError('Cannot save intervals')
    if project:
        known={x.id for x in store.sessions}
        additions=[]
        for k in keys:
            a,b,_=review.pending[k]
            if k not in known:
                additions.append(Session(project,a,b,b-a,rate,currency,note='Windows · confirmed manually',manual=True,id=k))
        if additions:store.replace_all(store.sessions+additions)
    for k in keys:review._retire(k,bool(project))
