"""Project controls, review reports and local history backups."""
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
from datetime import datetime,date
from collections import defaultdict
from pathlib import Path
import math
from . import business as b,fmt,vault,launch
from .currencies import canonical
from .i18n import tr

def lang(state):
    return lambda sk,en: sk if state.settings.language=='sk' else en

def launch_bar(d,parent):
    s=d.state
    if not getattr(s,'allow_launch',False):return
    t=lang(s)
    bar=ttk.Frame(parent)
    bar.pack(side='right')
    mode=ttk.Combobox(bar,values=['Linked','Resident'],width=10,state='readonly')
    mode.pack(side='left',padx=5)
    mode.current(int(s.resident))
    checks=[]
    def draw():
        for w in checks:w.destroy()
        checks.clear()
        if s.resident:
            w=ttk.Label(bar,text=t('Spustiť pri prihlásení · beží v pozadí','Start at login · stays open'))
            w.pack(side='left')
            checks.append(w)
            return
        for field,title in [('startWithResolve',t('Spustiť s Resolve','Start with Resolve')),('closeWithResolve',t('Zavrieť s Resolve','Close with Resolve'))]:
            v=tk.BooleanVar(bar,value=getattr(s.settings,field))
            w=ttk.Checkbutton(bar,text=title,variable=v,command=lambda k=field,x=v:s.update_settings(**{k:x.get()}))
            w.var=v
            w.pack(side='left',padx=5)
            checks.append(w)
    def change(event):
        resident=mode.current()==1
        if resident==s.resident:return
        msg=t('Resident sa spustí pri prihlásení a ostane v pozadí.','Resident starts at login and stays in the background.') if resident else t('Linked vypne štart pri prihlásení. Ak Resolve nebeží, Stintory sa ukončí.','Linked disables login startup and exits now if Resolve is closed.')
        if messagebox.askokcancel('Stintory',msg,parent=d.win):
            if not resident and d.root.grab_current():
                mode.current(int(s.resident))
                return
            try:launch.switch(s,resident)
            except OSError as exc:messagebox.showerror('Stintory',str(exc),parent=d.win)
        mode.current(int(s.resident))
        draw()
    mode.bind('<<ComboboxSelected>>',change)
    draw()

def panel(parent,name):
    win=tk.Toplevel(parent)
    win.title('Stintory   /   '+name)
    win.transient(parent)
    box=ttk.Frame(win,padding=18)
    box.pack(fill='both',expand=True)
    return win,box

def contract(d):
    s=d.state
    t=lang(s)
    name=d.selected
    if not name:
        messagebox.showinfo('Stintory',tr('Select a project'),parent=d.win)
        return
    p=b.policy(s.settings,name)
    win,f=panel(d.win,name)
    cur=p.get('currency',canonical(s.settings.currency))
    ttk.Label(f,text=name+'   ·   '+cur,font=('Segoe UI',15,'bold'),wraplength=440).grid(row=0,columnspan=2,sticky='w')
    stages=[t('Aktívny','Active'),t('Dokončený','Completed'),t('Archív','Archived')]
    render=[t('Plná sadzba','Full rate'),'50 %',t('Bez odmeny','Unpaid'),t('Vlastná sadzba','Custom rate')]
    modes=['full','half','free','custom']
    fields={}
    def row(k,title,values=None,default=0):
        i=len(fields)+1
        ttk.Label(f,text=title).grid(row=i,column=0,pady=5,sticky='w',padx=(0,12))
        if values:
            w=ttk.Combobox(f,values=values,state='readonly')
            w.current(default)
        else:
            w=ttk.Entry(f)
            w.insert(0,str(p.get(k,default)))
        w.grid(row=i,column=1,sticky='ew')
        fields[k]=w
    row('stage',t('Stav','Status'),stages,p.get('stage',0))
    row('rate',tr('Rate')+' / h · '+canonical(s.settings.currency),default=s.settings.rate_for(name))
    row('fixed',t('Cena','Pricing'),[t('Hodinová','Hourly'),t('Fixná','Fixed fee')],int(p.get('fixed',False)))
    row('fee',t('Fixná cena','Fixed fee')+' · '+cur)
    row('hours',t('Plánované hodiny','Hour limit'))
    row('budget',t('Rozpočet práce','Work budget')+' · '+cur)
    row('render',t('Renderovanie','Rendering'),render,modes.index(p.get('render','full')))
    local=canonical(s.settings.currency)
    row('custom',t('Vlastná sadzba','Custom rate')+' / h · '+local)
    fields['custom'].delete(0,'end')
    fields['custom'].insert(0,str(p.get('customRates',{}).get(local,0)))
    alerts=tk.BooleanVar(win,value=p.get('alerts',True))
    ttk.Checkbutton(f,text=t('Upozorniť pri 75, 90 a 100 %','Notify at 75, 90 and 100%'),variable=alerts).grid(row=9,columnspan=2,sticky='w',pady=8)
    ttk.Label(f,wraplength=435,text=t('Nula vypína limit. Sadzby platia pre nové relácie. Fixná cena platí pre celý projekt. Rozpočet sleduje hodinovú hodnotu práce v uvedenej mene.','Zero disables a limit. Rates apply to new sessions. Fixed pricing covers the entire project. Budget tracks hourly work value in the indicated currency.')).grid(row=10,columnspan=2,sticky='w')
    def toggle(*_):
        fields['fee'].config(state='normal' if fields['fixed'].current() else 'disabled')
        fields['custom'].config(state='normal' if fields['render'].current()==3 else 'disabled')
    for k in ('fixed','render'):fields[k].bind('<<ComboboxSelected>>',toggle)
    toggle()
    def save():
        try:
            a={k:float(fields[k].get().replace(',','.') or 0) for k in ('rate','hours','fee','budget','custom')}
            if any(not math.isfinite(x) or not 0<=x<=1e10 for x in a.values()):raise ValueError()
            a.update(currency=cur,fixed=bool(fields['fixed'].current()),stage=fields['stage'].current(),alerts=alerts.get(),render=modes[fields['render'].current()])
            if a['fixed'] and not a['fee']:raise ValueError()
        except ValueError:
            messagebox.showerror('Stintory',tr('Enter a valid hourly rate.'),parent=win)
            return
        if canonical(s.settings.currency)!=local:
            messagebox.showwarning('Stintory',t('Mena sa zmenila. Otvor nastavenia znova.','Currency changed. Reopen this dialog.'),parent=win)
            return
        a['customRates']={**p.get('customRates',{}),local:a['custom']}
        notices=dict(s.settings.budgetNotices)
        if any(a[k]!=p.get(k) for k in ('hours','budget')):notices.pop(name,None)
        s.update_settings(projectRates={**s.settings.projectRates,name:a.pop('rate')},policies={**s.settings.policies,name:a},budgetNotices=notices)
        if s.settings_unsaved:
            messagebox.showerror('Stintory',t('Nastavenia nie sú uložené','Settings not saved'),parent=win)
            return
        d._chart_key=None
        d.refresh()
        win.destroy()
    ttk.Button(f,text=tr('Save'),command=save).grid(row=11,columnspan=2,sticky='ew',pady=10)

def filters(box,s,callback):
    t=lang(s)
    bar=ttk.Frame(box,padding=6)
    bar.pack(fill='x')
    project=ttk.Combobox(bar,width=20,values=['']+s.project_names)
    project.pack(side='left')
    mode=ttk.Combobox(bar,width=13,state='readonly',values=[t('Všetko','All time'),t('Dnes','Today'),t('Týždeň','Week'),t('Mesiac','Month'),t('Rok','Year'),t('Vlastné','Custom')])
    mode.current(0)
    mode.pack(side='left',padx=5)
    def day():
        e=ttk.Entry(bar,width=12)
        e.insert(0,date.today().isoformat())
        e.pack(side='left',padx=2)
        return e
    start,end=day(),day()
    def read():
        return project.get(),*b.period(mode.current(),start.get(),end.get())
    def apply(*_):
        try:read()
        except ValueError:
            messagebox.showerror('Stintory','YYYY-MM-DD',parent=box)
            return
        callback()
    ttk.Button(bar,text=t('Zobraziť','Apply'),command=apply).pack(side='left')
    for w in (mode,project):w.bind('<<ComboboxSelected>>',apply)
    return read

def reports(d):
    s=d.state
    t=lang(s)
    win,f=panel(d.win,t('Prehľady','Reports'))
    tabs=ttk.Notebook(f)
    trees=[]
    def fill():
        try:name,a,z=read()
        except ValueError:return
        rows=[x for x in d._all() if (not name or x.project==name) and b.within(x.start,a,z)]
        totals=defaultdict(lambda:[0.,0.,0.,0.])
        activity=[]
        for x in rows:
            key=(x.project,canonical(x.currency))
            v=totals[key]
            v[0]+=x.duration_sec
            v[1]+=x.earnings
            v[2]+=x.render_seconds
            if x.note.startswith('Windows'):v[3]+=x.duration_sec
            activity.append((x.start,x.end,x.project,fmt.hms(x.duration_sec),x.note or tr('Session history')))
        for x,y,owner in s.review.pending.values():
            if not name and b.within(x,a,z):activity.append((x,y,'—',fmt.hms(y-x),t('Na kontrolu','Pending review')))
        for job in s.render_ledger.records.values():
            if (not name or job['project']==name) and b.within(job.get('observedAt',0),a,z):
                activity.append((job.get('observedAt',0),None,job['project'],fmt.hms(job['seconds']),'API · '+job.get('output','')))
        for tree in trees:tree.delete(*tree.get_children())
        shown=set()
        def ordering(item):
            (n,c),v=item
            cfg=b.policy(s.settings,n)
            return (cfg['currency'],-cfg['fee']) if cfg.get('fixed') and not a else (c,-v[1])
        for (n,c),(sec,cost,r,backup) in sorted(totals.items(),key=ordering):
            cfg=b.policy(s.settings,n)
            fixed=cfg.get('fixed')
            if fixed and not a and not z:
                if n in shown:continue
                shown.add(n)
                sec=sum(x.duration_sec for x in rows if x.project==n)
                cost=cfg['fee'];c=cfg['currency']
                r=sum(x.render_seconds for x in rows if x.project==n)
                backup=sum(x.duration_sec for x in rows if x.project==n and x.note.startswith('Windows'))
            value='FIX' if fixed and a else fmt.money(cost,c)
            avg=fmt.money(cost*3600/sec,c) if sec and value!='FIX' else '—'
            trees[0].insert('', 'end',values=(n,fmt.hms(sec),value,avg,fmt.hms(r),fmt.hms(backup)))
        for x,y,n,duration,note in sorted(activity,key=lambda i:i[0],reverse=True):
            trees[1].insert('','end',values=(fmt.session_date(x),fmt.session_date(y) if y else '—',n,duration,note))
        for x,y,n,kind in reversed(s.events.rows()):
            if (not name or name==n) and b.within(x,a,z):
                trees[2].insert('','end',values=(fmt.session_date(x),fmt.session_date(y),n,fmt.hms(y-x),kind))
        sec,cash=b.report(rows,s.settings)
        amounts=defaultdict(float)
        hours=defaultdict(float)
        for x in rows:
            cfg=b.policy(s.settings,x.project)
            if cfg.get('fixed'):
                if not a:hours[cfg['currency']]+=x.duration_sec
                continue
            c=canonical(x.currency)
            amounts[c]+=x.earnings
            hours[c]+=x.duration_sec
        for n in shown:
            cfg=b.policy(s.settings,n)
            amounts[cfg['currency']]+=cfg['fee']
        avg={c:v*3600/hours[c] for c,v in amounts.items() if hours[c]}
        summary.config(text=f'{len(rows)}   ·   {fmt.hms(sec)}   ·   {b.money(amounts)}   ·   {b.money(avg)} / h')
    read=filters(f,s,fill)
    summary=ttk.Label(f,font=('Segoe UI',13,'bold'))
    summary.pack(anchor='w',pady=8)
    tabs.pack(fill='both',expand=True)
    timecols=[tr('From'),tr('To'),tr('Project'),tr('Duration'),t('Detail','Detail')]
    for title,cols in [(t('Zárobky','Earnings'),[tr('Project'),tr('Duration'),tr('Earnings'),'/ h','Render','Windows']), (t('Aktivita','Activity'),timecols),(t('Priebeh merania','Tracking log'),timecols)]:
        frame=ttk.Frame(tabs)
        tabs.add(frame,text=title)
        tree=ttk.Treeview(frame,show='headings',columns=[str(i) for i in range(len(cols))])
        for i,k in enumerate(cols):
            tree.heading(str(i),text=k)
            tree.column(str(i),width=145 if i<3 else 115)
        scroll=ttk.Scrollbar(frame,command=tree.yview)
        scroll.pack(side='right',fill='y')
        tree.config(yscrollcommand=scroll.set)
        tree.pack(fill='both',expand=True)
        trees.append(tree)
    ttk.Label(f,text=t('FIX sa započíta raz za celý projekt. Za kratšie obdobie sa nezapočítava. Čas API označuje zistenie renderu.','FIX is shown once for the full project only. API timestamps indicate when a render was detected.')).pack(pady=5)
    ttk.Button(f,text=t('Obnoviť','Refresh'),command=fill).pack(anchor='e')
    fill()

def backups(d):
    s=d.state
    t=lang(s)
    root=Path(s.store.directory)
    win,f=panel(d.win,t('História','History'))
    ttk.Label(f,wraplength=440,text=t('Záloha obsahuje iba uložené relácie. Obnova nahradí históriu a najprv odloží jej aktuálnu kópiu. Nastavenia, renderovacia fronta a čas na kontrolu ostanú bez zmeny.','Only saved sessions are included. Restore replaces history after saving a copy. Settings, render jobs and pending time stay unchanged.')).pack(pady=10)
    def action(restore):
        try:
            if restore:
                if not s.settings.trackingPaused or s.current or s.save_pending:
                    raise ValueError(tr('Pause tracking'))
                path=filedialog.askopenfilename(parent=win,initialdir=root/'history-backups',filetypes=[('JSON','*.json')])
                if not path:return
                rows=vault.load_backup(path)
                if not messagebox.askyesno('Stintory',t('Nahradiť históriu? ','Replace history? ')+str(len(rows))+' · '+fmt.hms(sum(x.duration_sec for x in rows)),default='no',parent=win):return
                if s.current or not s.settings.trackingPaused or any(x.id in s.review.pending for x in rows):raise ValueError('History conflict')
                vault.snapshot(root,True)
                s.store.replace_all(rows)
                s._rebuild_stats(force=True)
                d.refresh()
                win.destroy()
            else:messagebox.showinfo('Stintory',str(vault.snapshot(root,True)),parent=win)
        except (ValueError,OSError,TypeError,KeyError,OverflowError,AttributeError) as e:
            messagebox.showerror('Stintory',str(e),parent=win)
    for k,title in enumerate([t('Zálohovať históriu','Back up history'),t('Obnoviť históriu','Restore history')]):
        ttk.Button(f,text=title,command=lambda i=k:action(i)).pack(fill='x',pady=4)
