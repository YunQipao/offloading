"""Read-only checks on the source data. Regenerate summary CSVs and the training graph."""
from pathlib import Path
import json,hashlib
import pandas as pd
import numpy as np

R=Path('results')
M=Path('models')
chosen=json.loads((R/'selected.json').read_text())
winner=chosen['seed']
for name,h in chosen['sha256'].items():assert hashlib.sha256((M/name).read_bytes()).hexdigest()==h
assert chosen['old_sha256']==hashlib.sha256(Path('../../v8/src/dgma/actor.bin').read_bytes()).hexdigest()
records=[]
curves=[]
for seed in [50101,50102,50103]:
    log=json.loads((R/f'training/{seed}.json').read_text())
    val=pd.DataFrame(log['validation'])
    train=pd.read_csv(R/f'training/{seed}.csv')
    assert val.block.tolist()==list(range(0,1025,32)) and train.block.tolist()==list(range(1,1025))
    assert np.isfinite(train.iloc[1:].to_numpy()).all()
    assert train.updates.iloc[-1]==8177 and log['transitions']==131072
    assert val.tasks.nunique()==1 and np.allclose(np.array(log['weights']).sum(1),1)
    idx=val.raw_utility.idxmax()
    assert log['selected']==val.block[idx] and log['score']==val.raw_utility[idx]
    assert log['sha256']==chosen['sha256']['actor.bin' if seed==winner else f'actor_{seed}.bin']
    late=val.raw_utility.iloc[-8:]
    records.append(dict(seed=seed,best_block=log['selected'],initial=val.raw_utility[0],
                best=val.raw_utility[idx],final=val.raw_utility.iloc[-1],
                gap_from_peak=val.raw_utility[idx]-val.raw_utility.iloc[-1],
                prev8=val.raw_utility.iloc[-16:-8].mean(),last8=late.mean(),
                last8_sd=late.std(),slope_per_100_blocks=np.polyfit(val.block.iloc[-8:],late,1)[0]*100,
                initial_on=100*val.raw_on[0],best_block_on=100*val.raw_on[idx],
                final_on=100*val.raw_on.iloc[-1],late_td=train.mean_abs_td.iloc[-256:].mean(),
                seconds=log['seconds'],peak_mib=log['peak_bytes']/2**20))
    curves.append((val,train))
assert max(records,key=lambda q:q['best'])['seed']==winner
pd.DataFrame(records).to_csv(R/'trend.csv',index=False,float_format='%.8f')
index=np.random.default_rng(88129).integers(0,20,size=(10000,20))
out=[]
def compare(experiment,group,paired,ref):
    assert len(paired)==20 and not paired.isnull().any().any()
    for p in sorted(paired.columns):
        x=paired[p].to_numpy()
        delta=paired[ref].to_numpy()-x
        bounds=np.quantile(delta[index].mean(1),[.025,.975])
        out.append(dict(experiment=experiment,group=group,reference=ref,policy=p,
            mean=x.mean(),delta=delta.mean(),lo=bounds[0],hi=bounds[1],
            wins=int((delta>0).sum()),losses=int((delta<0).sum())))

flows=pd.read_csv(R/'panel.csv',dtype={'hash':str,'flag_check':str})
assert len(flows)==880 and flows.groupby(['seed','env']).hash.nunique().eq(1).all()
assert not flows.duplicated(['seed','env','policy']).any()
assert flows.groupby(['seed','env']).size().eq(11).all()
assert flows.groupby(['seed','load']).hash.nunique().eq(1).all()
flows['on_pct']=100*flows.on_time/flows.n
flows['fg_kb_per_job']=flows.fg_kb/flows.requests
flows['offsite_pct']=100*flows.offsite/flows.blocks
cols=['on_pct','mean_ms','p95_ms','tail_growth_ms','drain_ms','fg_kb_per_job','offsite_pct']
summaries=[]
for group,rows in [('all',flows),*flows.groupby('env')]:
    stats=rows.groupby('policy')[cols].mean()
    stats.loc[['eco','greedy'],'offsite_pct']=np.nan
    summaries.append(stats.reset_index().assign(group=group))
    z=rows.groupby(['seed','policy']).on_pct.mean().unstack()
    for mode in ('raw','plus'):compare('long_on_pct',group,z,'v9_'+mode)
pd.concat(summaries).to_csv(R/'long.csv',index=False,float_format='%.8f')

tasks=pd.read_csv(R/'trajectories.csv')
assert tasks.input.nunique()==1 and tasks.groupby('group').n.nunique().eq(1).all()
assert sorted(tasks.group.unique())==list(range(20))
assert not tasks.duplicated(['group','policy','mode']).any()
tasks.groupby(['mode','policy'])[['utility','on_pct']].mean().to_csv(R/'short.csv',float_format='%.8f')
for mode,rows in tasks.groupby('mode'):
    for metric in ('utility','on_pct'):
        z=rows.pivot(index='group',columns='policy',values=metric)
        compare('trajectory_'+metric,mode,z,f'best_{winner}')
dag=pd.read_csv(R/'dag_test.csv')
assert len(dag)==280 and dag.tasks.eq(800).all() and (dag.depth>1).all()
assert dag.groupby('seed')[['arcs','multi_pct','handoffs','depth']].nunique().eq(1).all().all()
assert np.allclose(dag[dag.policy=='local'].utility,0,atol=1e-8)
dag.groupby(['ghz','policy'])[['utility','on_pct','delay_s','energy_J','edge_pct']].mean().to_csv(
    R/'dag.csv',float_format='%.8f')
for ghz,rows in dag.groupby('ghz'):
    for metric in ('utility','on_pct'):
        compare('dag_'+metric,ghz,rows.pivot(index='seed',columns='policy',values=metric),'fit')
pd.DataFrame(out).to_csv(R/'paired.csv',index=False,float_format='%.8f')
print('Matched long-flow jobs per policy',flows[flows.policy=='eco'].n.sum())
print('Matched trajectory jobs per policy',tasks.groupby(['policy','mode']).n.sum().unique())
print('Mean DAG properties',dag[['arcs','depth','multi_pct','handoffs']].mean().to_dict())
print('Selection',winner,chosen['block'])
print('Mean long-flow metrics')
print(summaries[0][['policy','on_pct','mean_ms','p95_ms']].round(3).to_string(index=False))

def chart():
    palette=['#10705d','#bc511e','#3c57ae']
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="834" viewBox="0 0 1280 834">',
         '<rect width="1280" height="834" fill="#f7f8fb"/>',
         '<g font-family="Arial, sans-serif" fill="#25364b" font-size="14">']
    def text(x,y,title,size=14,anchor='start',bold=400):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-weight="{bold}" font-size="{size}">{title}</text>')
    text(36,46,'DGMA   /   training and validation',28,bold=700)
    text(36,75,'Three independent runs   ·   Thin vertical marker at selected actor checkpoint   ·   CPU calibration uses separate seeds',15)
    dag_train=pd.read_csv(R/'dag_training.csv')
    blocks=[(q.block.to_numpy(),q.raw_utility.to_numpy()) for q,t in curves]
    on=[(q.block.to_numpy(),100*q.raw_on.to_numpy()) for q,t in curves]
    td=[(t.block.iloc[31::32].to_numpy(),t.mean_abs_td.rolling(32,min_periods=30).mean().iloc[31::32].to_numpy()) for q,t in curves]
    native=[(d.step.to_numpy(),d.validation_utility.to_numpy()) for _,d in dag_train.groupby('seed')]
    for i,(title,series) in enumerate([('Raw validation utility',blocks),('Raw on-time rate (%)',on),
        ('Mean absolute TD error per 32 blocks',td),('Continuous CPU calibration on DAGs · utility',native)]):
        x=35+615*(i%2);y=100+355*(i//2)
        svg.append(f'<rect x="{x}" y="{y}" width="592" height="333" fill="white" rx="10"/>')
        text(x+22,y+30,title,17,bold=700)
        for j,c in enumerate(palette):
            x0=x+65+170*j
            svg.append(f'<path d="M{x0} {y+54}h26" stroke="{c}" stroke-width="3"/>')
            text(x0+32,y+59,str((73002 if i==3 else 50101)+j),13)
        yvals=np.concatenate([v for _,v in series]);low=float(yvals.min());high=float(yvals.max())
        pad=max(.0001,.08*(high-low));low-=pad;high+=pad
        limit=300 if i==3 else 1024
        X=lambda t:x+70+497*t/limit
        Y=lambda v:y+268-187*(v-low)/(high-low)
        for tick in np.linspace(low,high,5):
            svg.append(f'<path d="M{X(0)} {Y(tick)}h497" stroke="#dfe5ec" stroke-width="1"/>')
            text(x+61,Y(tick)+4,f'{tick:.2f}',12,'end')
        for t in np.linspace(0,limit,5):text(X(t),y+289,str(int(t)),13,'middle')
        text(x+315,y+316,'Optimizer step' if i==3 else 'Training block',13,'middle')
        if i<3:svg.append(f'<path d="M{X(chosen["block"])} {y+81}v187" stroke="#8b98a6" stroke-dasharray="4 4"/>')
        for c,(ax,ay) in zip(palette,series):
            points=' '.join(f'{X(a):.2f},{Y(b):.2f}' for a,b in zip(ax,ay))
            svg.append(f'<polyline points="{points}" fill="none" stroke="{c}" stroke-width="2.25" stroke-linejoin="round"/>')
    svg.append('</g></svg>')
    (R/'curves.svg').write_text('\n'.join(svg)+'\n')
chart()
