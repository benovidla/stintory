"""Accounting policies. A render is always a subset of a session."""
from collections import defaultdict
from datetime import date,datetime,timedelta
from .currencies import canonical
from . import fmt

def policy(settings,name):
    return settings.policies.get(name,{})

def render_rate(settings,name):
    p=policy(settings,name)
    mode=p.get('render','full')
    if mode=='custom':
        return p.get('customRates',{}).get(canonical(settings.currency),0.)
    if mode=='free': return 0.
    if mode=='half': return settings.rate_for(name)*.5
    return None

def split(s):
    render=min(s.duration_sec,s.render_seconds) if s.render_rate is not None else 0
    if s.duration_sec>render: yield s.rate,s.duration_sec-render
    if render: yield s.render_rate,render

def money(values):
    return ' / '.join(fmt.money(x,k) for k,x in sorted(values.items())) or '—'

def report(rows,settings):
    secs=0.; totals=defaultdict(float); fixed=set()
    for s in rows:
        secs+=s.duration_sec
        if policy(settings,s.project).get('fixed'):
            fixed.add(s.project)
        else: totals[canonical(s.currency)]+=s.earnings
    return secs,money(totals)+('  + FIX × '+str(len(fixed)) if fixed else '')

def earnings(settings,name,p):
    cfg=policy(settings,name)
    return fmt.money(cfg['fee'],cfg['currency'])+' · FIX' if cfg.get('fixed') else money(p.get('earnings',{}))

def thresholds(state):
    s=state.current
    if not s: return
    settings=state.settings
    cfg=policy(settings,s.project)
    if not cfg.get('alerts'): return
    key=(s.project,state.store.version,cfg.get('currency'))
    if getattr(state,'_budget_key',None)!=key:
        rows=[x for x in state.sessions if x.project==s.project]
        state._used=(sum(x.duration_sec for x in rows),sum(x.earnings for x in rows if canonical(x.currency)==cfg['currency']))
        state._budget_key=key
    hours=(state._used[0]+s.duration_sec)/3600
    amount=state._used[1]+(s.earnings if canonical(s.currency)==cfg['currency'] else 0)
    ratio=max(hours/cfg['hours'] if cfg['hours'] else 0,amount/cfg['budget'] if cfg['budget'] else 0)
    limit=max([x for x in (75,90,100) if ratio*100>=x] or [0])
    if limit>settings.budgetNotices.get(s.project,0):
        state.update_settings(budgetNotices={**settings.budgetNotices,s.project:limit})
        state.toast_fn(title=('Rozpočet' if settings.language=='sk' else 'Budget')+f' · {limit}%',
          subtitle=s.project,kind='switch',play_sound=not settings.silentMode and settings.playSoundOnStart,sound_name=settings.soundName)

def period(mode,start='',end='',today=None):
    today=today or date.today()
    if mode==0:return None,None
    if mode==1:return today,today
    if mode==2:return today-timedelta(days=today.weekday()),today
    if mode==3:return today.replace(day=1),today
    if mode==4:return today.replace(day=1,month=1),today
    a,b=date.fromisoformat(start),date.fromisoformat(end)
    if b<a:raise ValueError('YYYY-MM-DD')
    return a,b

def within(ts,a,b):
    d=datetime.fromtimestamp(ts).date()
    return (not a or a<=d) and (not b or b>=d)
