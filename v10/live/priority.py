"""Exploratory, post-diagnostic test on fresh input sequences, host counts unchanged."""
from pathlib import Path
import subprocess
for remote in [False,True]:
    d=Path('bin/multi' if remote else 'bin')
    s=(d/('run.cpp' if remote else 'live.cpp')).read_text()
    def patch(a,b):
        global s
        assert s.count(a)==1,a
        s=s.replace(a,b)
    s=s[:s.index('    for(string a:')]+'''    for(string a:{"direct","priority","shortlist"})
        menu.emplace_back(a,true);
'''+s[s.index('    T base=ns();'):]
    patch('arm=="guard"||arm=="budget"','arm=="shortlist"||arm=="budget"')
    patch('store[d].freq[k]++;','''store[d].freq[k]++;
            // Preserve active and earlier query order. An ASK consumes only
            // its local CPU and never depends on a pending compute or transfer.
            if(arm!="direct"){
                auto fresh=prev(ops.end());
                auto pos=find_if(ops.begin(),fresh,[&](auto& op){
                    return op.kind==PACK&&!op.active&&op.u==d;
                });
                if(pos!=fresh)ops.splice(pos,ops,fresh);
            }''')
    s=s.replace('RNG order(726310);','RNG order(738888);').replace('RNG order(726368);','RNG order(738888);')
    (d/'priority.cpp').write_text(s)
    subprocess.run(['g++','-std=c++17','-O3','-Ibin','-I../v9/src','-I../v9/live','-Ilive',str(d/'priority.cpp'),'-o',str(d/'priority'),'-lbz2','-lz'],check=True)
d=Path('results/priority')
d.mkdir()
subprocess.run('bin/priority bin/corpus 41700 12 results/priority 25'.split(),check=True)
