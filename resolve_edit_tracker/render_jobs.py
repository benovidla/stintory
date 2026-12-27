"""Read-only Deliver queue accounting, independent of session billing.

Only completed jobs with Resolve's explicit millisecond duration are recorded.
A pre-existing completed job is not automatically backfilled: its completion
may predate installation or have occurred while tracking was disabled.
"""
import math
import os
import hashlib
from .util import read_json, write_json_atomic, Log


def job_state(value):
    value = str(value or '').strip().casefold().replace(' ', '')
    if value in ('complete', 'completed'): return 'complete'
    if value in ('rendering', 'inprogress', 'running'): return 'active'
    if value in ('ready', 'queued', 'pending', 'notstarted', 'waiting'): return 'queued'
    if value in ('failed', 'error', 'cancelled', 'canceled', 'stopped', 'aborted'): return 'failed'
    return 'unknown'


def duration_seconds(value):
    # The source field is explicitly milliseconds; never parse ETA, frame count,
    # media duration, or unlabelled strings as the actual elapsed render time.
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try: result = float(value) / 1000
    except (ValueError, TypeError, OverflowError): return None
    return result if math.isfinite(result) and 0 < result <= 365 * 86400 else None


class RenderLedger:
    def __init__(self, directory):
        self.path = os.path.join(directory, 'render_jobs.json')
        self.version = 0
        self.records = {}
        self.pending = {}
        self.blocked = set()
        self.previous = None
        self.available = False
        self.import_request = None
        self.error = None
        if os.path.exists(self.path):
            raw = read_json(self.path)
            if not isinstance(raw, dict) or raw.get('schema') != 1 or not all(isinstance(raw.get(k), t) for k,t in [('records',dict),('pending',dict),('blocked',list)]):
                self.error = 'Render history cannot be read; original file preserved.'
                Log.write(self.error)
            else:
                self.records = raw['records']; self.pending = raw['pending']
                try:
                    self.blocked = set(raw['blocked'])
                    for key in self.records.keys() | self.pending.keys() | self.blocked:
                        if not isinstance(key, str) or key.count(':') not in (0, 2):
                            raise ValueError('Invalid job key')
                    assert all(isinstance(k,str) for k in self.blocked)
                    for record in self.records.values():
                        assert isinstance(record,dict) and isinstance(record['project'],str) and isinstance(record['output'],str) and isinstance(record['timeline'],str)
                        assert isinstance(record['seconds'],(int,float)) and math.isfinite(record['seconds']) and record['seconds'] > 0
                    assert all(isinstance(k,str) and isinstance(v,str) for k,v in self.pending.items())
                except (AssertionError, KeyError, TypeError, ValueError, OverflowError):
                    self.records = {}; self.pending = {}; self.error = 'Invalid render history; original file preserved.'; Log.write(self.error)

    def _save(self, before):
        if self.error: return
        try:
            write_json_atomic(self.path, {'schema':1,'records':self.records,'pending':self.pending,'blocked':sorted(self.blocked)})
        except (OSError, ValueError) as exc:
            self.records,self.pending,self.blocked = before
            self.error = 'Could not save render history; existing file preserved.'
            Log.write(self.error)
            return
        self.version += 1

    def interrupt(self):
        self.previous = None

    def exclude(self, project=None):
        self.interrupt()
        self.import_request = None
        keys = [k for k,p in self.pending.items() if project is None or p.casefold() == project.strip().casefold()]
        if keys and not self.error:
            before=(dict(self.records),dict(self.pending),set(self.blocked))
            self.blocked.update(keys)
            for k in keys: self.pending.pop(k,None)
            self._save(before)

    def request_import(self, project, now):
        self.import_request = (project,now+60)

    def _entries(self, project, project_id, jobs):
        """Keep old schema-1 keys readable. Do not mix jobs across projects.

        A missing UUID can match an existing key by project name and job.
        Ambiguous matches are excluded, never guessed. Legacy blocked keys
        did not store their owner so must remain blocked globally.
        """
        def digest(value):
            return hashlib.sha256(value.encode('utf-8')).hexdigest()

        owner = digest(project)
        uid = digest(project_id) if project_id else ''
        known = {}
        for key in self.records.keys() | self.pending.keys() | self.blocked:
            if ':' in key:
                known.setdefault(key.partition(':')[0], []).append(key)
        for job in jobs:
            if not isinstance(job, dict) or not isinstance(job.get('id'), str) or not job['id']:
                continue
            legacy = digest(job['id'])
            if (legacy in self.blocked or self.pending.get(legacy) == project
                    or self.records.get(legacy, {}).get('project') == project):
                yield legacy, job
                continue
            scoped = ':'.join((legacy, owner, uid))
            matches = []
            for key in known.get(legacy, ()):
                _, name, token = key.split(':', 2)
                if (token == uid if token and uid else name == owner):
                    matches.append(key)
            if len(matches) > 1:
                continue
            yield matches[0] if matches else scoped, job

    def observe(self, project, project_id, jobs, allowed, now):
        if self.error or not project or not isinstance(jobs,list):
            self.interrupt(); return
        # JobId is a unique Resolve queue identifier; use the project UUID when
        # available. Hashes avoid storing names/paths for excluded jobs.
        scope = project_id or project
        entries = list(self._entries(project, project_id, jobs))
        before = (dict(self.records), dict(self.pending), set(self.blocked))
        ids = {k for k,_ in entries}
        prior = self.previous
        continuous = prior is not None and prior[0] == scope and 0 <= now-prior[1] <= 12 and prior[3] and allowed
        self.previous = (scope,now,ids,allowed)
        self.available = True
        explicit = bool(allowed and self.import_request and self.import_request[0] == project and now <= self.import_request[1])
        if self.import_request and (now > self.import_request[1] or self.import_request[0] != project):
            self.import_request = None
        for key,j in entries:
            state = job_state(j.get('status'))
            try: percentage = float(j.get('percentage'))
            except (TypeError, ValueError, OverflowError): percentage = -1
            # JobStatus is localized. Use the numeric completion and error
            # flag when the textual status is not recognized. This reports
            # Resolve's duration, not independent proof of output integrity.
            if j.get('error') or state == 'failed': state = 'failed'
            elif percentage == 100 and state == 'unknown': state = 'complete'
            elif state == 'complete' and 0 <= percentage < 100: state = 'unknown'
            elif state == 'unknown' and 0 <= percentage < 100: state = 'queued' if percentage == 0 else 'active'
            if not allowed:
                self.pending.pop(key,None)
                if key not in self.records: self.blocked.add(key)
                continue
            if key in self.blocked:
                # Exclusions persist for this job ID. A freshly added queue job
                # will get a fresh ID; never backfill a job seen while paused.
                continue
            if key in self.records:
                continue  # same queue ID is imported at most once, even after restart
            if state == 'failed':
                self.pending.pop(key,None)
                continue
            if state in ('active','queued') or (continuous and key not in prior[2]):
                self.pending[key] = project
            if state == 'complete' and (key in self.pending or explicit):
                seconds = duration_seconds(j.get('milliseconds'))
                if seconds is None: continue  # retry on next poll; never invent duration
                self.records[key] = {'project':project,'timeline':str(j.get('timeline') or ''),
                                     'output':str(j.get('output') or ''),'seconds':seconds,'observedAt':now}
                self.pending.pop(key,None)
        if before != (self.records,self.pending,self.blocked): self._save(before)

    def totals(self):
        totals = {}
        for record in self.records.values():
            project = record['project']; totals[project] = totals.get(project,0.) + record['seconds']
        return totals
