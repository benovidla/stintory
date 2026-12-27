"""One-off, read-only Resolve render queue diagnostic; prints no file/project paths or names."""
import json
import subprocess
import sys
from pathlib import Path


def worker():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from resolve_edit_tracker import probe
    dvr, reason = probe.setup_env()
    if dvr is None: return {'error':reason}
    resolve=dvr.scriptapp('Resolve')
    if resolve is None: return {'error':'Resolve scripting not connected'}
    pm=resolve.GetProjectManager(); project=pm.GetCurrentProject() if pm is not None else None
    if project is None: return {'error':'Open a project in Resolve first'}
    jobs=project.GetRenderJobList()
    if not isinstance(jobs,(tuple,list)): return {'error':'Unexpected render job list type: '+type(jobs).__name__}
    data={'resolveVersion':probe.resolve_version(resolve),'jobCount':len(jobs),'jobs':[]}
    for i,job in enumerate(jobs[-20:],1):
        if not isinstance(job,dict) or not job.get('JobId'): continue
        try: status=project.GetRenderJobStatus(job['JobId'])
        except Exception as exc: status=None
        row={'sample':i,'jobKeys':sorted(str(k) for k in job)}
        if isinstance(status,dict):
            row['statusKeys']=sorted(str(k) for k in status)
            for k in ['JobStatus','CompletionPercentage','TimeTakenToRenderInMs','EstimatedTimeRemainingInMs']:
                if k in status and isinstance(status[k],(str,int,float,bool,type(None))): row[k]=status[k]
            row['hasError']=bool(status.get('Error'))
        else: row['statusType']=type(status).__name__
        data['jobs'].append(row)
    return data


if __name__=='__main__':
    if '--worker' in sys.argv:
        try: print(json.dumps(worker(),ensure_ascii=True,indent=2,default=str),flush=True)
        except Exception as e: print(json.dumps({'errorType':type(e).__name__}),flush=True)
    else:
        try:
            r=subprocess.run([sys.executable,'-u',__file__,'--worker'],capture_output=True,text=True,timeout=25)
            print(r.stdout or 'Resolve returned no diagnostic data.')
        except subprocess.TimeoutExpired: print('Resolve API timed out after 25 seconds; no user files changed.')
        print('Read only. No project names or output filenames included. Copy this output to report a problem.')
