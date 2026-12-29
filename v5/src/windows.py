"""Explain why an empty, frame-only directory cannot cover every observed reuse."""
from pathlib import Path
import pandas as pd

def main():
    out=[]
    for r in pd.read_csv('checks/redcheck.csv').itertuples():
        q=pd.read_csv('checks/sql_%s.csv'%r.instance_id)
        a=q[q.ready==1]
        completed=q.finish_ns.to_numpy()[a.key]
        assert (completed<a.at_ns).all()
        def same(minutes):
            step=60_000_000_000*minutes
            return int((completed//step==a.at_ns//step).sum())
        out.append(dict(instance_id=r.instance_id,valid=r.valid,ready=len(a),
                        within_60s=int(((a.at_ns-completed)<60_000_000_000).sum()),
                        same_5min=same(5),same_30min=same(30),max_frame_hits=len(a)-same(30)))
    df=pd.DataFrame(out)
    for f in ['sql.csv','sql_extra.csv']:
        m=pd.read_csv(Path('runs/Real')/f).merge(df[['instance_id','max_frame_hits']],on='instance_id')
        assert (m.loc[m.method.isin(['density','cap']),'covered']<=m.loc[m.method.isin(['density','cap']),'max_frame_hits']).all()
    print(df.drop(columns=['instance_id']).sum())
    df.to_csv('runs/Real/windows.csv',index=False)
if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    main()
