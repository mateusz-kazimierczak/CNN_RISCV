"""Build or run a private instrumented WSL overlay using the qualified Stage 7 runner."""
import argparse
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
import build as hardware

def measure(project, cap, delay, export, attempt):
    base = project / 'builds' / f'X5-k{cap}-l{delay}'
    hw = hardware.read(base/'build.json')
    old = hardware.S1 if cap == 16 else hardware.S2
    sys.path.insert(0, str(old))
    from tools.cvw import run
    directory = project/'attempts'/attempt
    directory.mkdir(parents=True, exist_ok=False)
    shutil.copytree(base/'overlay',directory/'overlay',symlinks=True)
    shutil.copytree(export,directory/'inputs')
    inputs=directory/'inputs'
    run.run(SimpleNamespace(configuration='X5',contract=inputs/'contract.json',inputs=inputs,
        output=directory/'runs',wally=directory/'overlay',jobs=2,timeout=43200,max_cycles=50000000000,
        expected_simulator_sha256=hw['simulator_sha256'],profile_events=True,profile_units=inputs/'units.txt'))
    r=hardware.read(directory/'runs/run.json')
    assert r['status']=='PASS' and r['elf_sha256']==hardware.digest(inputs/'X5.elf')
    print(attempt,r['events_sha256'],flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('project',type=Path);p.add_argument('capacity',type=int);p.add_argument('delay',type=int)
    p.add_argument('--export',type=Path);p.add_argument('--attempt')
    a=p.parse_args()
    if a.export:
        measure(a.project.resolve(),a.capacity,a.delay,a.export,a.attempt)
    else:
        hardware.build(a.project.resolve(),'X5',a.capacity,a.delay)
