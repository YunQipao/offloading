"""Replace this SSH process so only the worker's binary payload uses stdout."""
import sys,os
from pathlib import Path
folder,seed,count,batches=sys.argv[1:]
d=Path('results')/folder
d.mkdir(exist_ok=False)
os.execv('bin/multi/priority' if folder.startswith('remote_priority') else 'bin/multi/bench',['bin/multi/bench','bin/corpus',seed,count,str(d),batches])
