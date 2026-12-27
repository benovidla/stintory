"""Review independent Windows intervals. Never trust a stale selection."""
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox
from .fmt import hms,money
from .review import groups,finish_many

def show_review(parent, state):
    review = state.review
    def tr(sk, en):
        return sk if state.settings.language == 'sk' else en
    win = tk.Toplevel(parent)
    win.title(tr("Čas na kontrolu", "Review time"))
    win.transient(parent)
    box = ttk.Frame(win,padding=16)
    box.pack(fill='both',expand=True)
    ttk.Label(box,wraplength=620,text=tr(
        "Aktivita v okne Resolve bez potvrdenia API. Vyber ukončené úseky a skontroluj projekt. Ak si čas už doplnil ručne, vyraď úseky.",
        "Resolve foreground activity without API confirmation. Select finished intervals and check the project. Skip time already recorded manually.")).pack(anchor='w',pady=8)
    tree = ttk.Treeview(box,columns=('date','time','suggestion'),show='tree headings',height=10)
    for k,title,width in [('date',tr('Miestny čas','Local time'),255),('time',tr('Trvanie','Duration'),100),('suggestion',tr('Pred výpadkom','Before outage'),235)]:
        tree.heading(k,text=title)
        tree.column(k,width=width)
    tree.column('#0',width=72,stretch=False)
    mapping={}
    bar=ttk.Scrollbar(box,command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    bar.pack(side='right',fill='y')
    tree.pack(fill='both',expand=True)
    select=ttk.Combobox(box,values=[n for n in state.project_names if not state.is_ignored(n)])
    select.pack(fill='x',pady=8)
    footer=ttk.Label(box)
    footer.pack(anchor='w')
    def populate():
        tree.delete(*tree.get_children())
        owners={s.id:s.project for s in state.sessions}
        if state.current:
            owners[state.current.id]=state.current.project
        mapping.clear()
        for a,b,owner,items in groups(review):
            key='group'+items[0]
            mapping[key]=items
            stamp=datetime.fromtimestamp(a).strftime('%Y-%m-%d %H:%M:%S')+' – '+datetime.fromtimestamp(b).strftime('%H:%M:%S')
            secs=sum(review.pending[k][1]-review.pending[k][0] for k in items)
            tree.insert('', 'end', iid=key,text=str(len(items))+' ×',values=(stamp,hms(secs),owners.get(owner,'—')))
            if len(items)>1:
                for i in items:
                    x,y,_=review.pending[i]
                    mapping[i]=[i]
                    tree.insert(key,'end',iid=i,values=(datetime.fromtimestamp(x).strftime('%H:%M:%S')+' – '+datetime.fromtimestamp(y).strftime('%H:%M:%S'),hms(y-x),'Windows'))
        footer.config(text=tr('Na kontrolu vrátane živého úseku','Pending including live interval')+'  '+hms(review.total))
    def apply(skip=False):
        keys=list(dict.fromkeys(k for row in tree.selection() for k in mapping.get(row,[])))
        name=select.get().strip()
        if not keys or (not skip and (not name or state.is_ignored(name))):
            messagebox.showinfo(win.title(),tr('Vyber úseky a povolený projekt.','Choose intervals and an allowed project.'),parent=win)
            return
        if any(k not in review.pending or k==review.live for k in keys):
            populate()
            return
        secs=sum(review.pending[k][1]-review.pending[k][0] for k in keys)
        rate=state.settings.rate_for(name)
        currency=state.settings.currency
        target=tr("Vyradiť","Skip") if skip else f'{name} · {rate:g} {currency}/h'
        if not skip:
            target+='  ·  '+('FIX' if state.settings.policies.get(name,{}).get('fixed') else money(secs*rate/3600,currency))
        if not messagebox.askyesno(win.title(),target+' · '+hms(secs)+'?',parent=win,default='no'):
            return
        try:
            if skip or not state.is_ignored(name):
                finish_many(review,keys,state.store,None if skip else name,rate,currency)
        except (OSError,ValueError) as exc:
            messagebox.showerror(win.title(),str(exc),parent=win)
        state._rebuild_stats(force=True)
        populate()
    ttk.Button(box,text=tr('Pridať k projektu','Add to project'),command=apply).pack(side='left',pady=8)
    ttk.Button(box,text=tr('Vybrať všetko','Select all'),command=lambda:tree.selection_set(tree.get_children())).pack(side='left',padx=5)
    ttk.Button(box,text=tr('Vyradiť','Skip'),command=lambda:apply(True)).pack(side='left',padx=8)
    ttk.Button(box,text=tr('Obnoviť','Refresh'),command=populate).pack(side='right')
    populate()
