"""Strict validation of genuine local trial logs and ASCII summary."""
import collections
import json
import math
import re
import statistics
import sys
from common import ROOT, WORKERS, FIELDS, STUDENT, STUDENT_ID


def check(condition,message):
    if not condition:
        raise ValueError(message)


def close(a,b):
    return math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-8)


def verify():
    rows=[]; hashes={}; hosts=set(); intervals=[]
    for task in range(1,5):
        path=ROOT/'logs'/f'task{task}.jsonl'
        with path.open(encoding='utf-8') as f:
            records=[json.loads(line) for line in f if line.strip()]
        modes=('ipc','shared_memory') if task==4 else ('default',)
        repeats=3 if task==1 else (1 if task==4 else 2)
        expected={(p,m,t) for p in WORKERS for m in modes for t in range(1,repeats+1)}
        observed={(r['p'],r['mode'],r['trial']) for r in records}
        check(observed==expected and len(records)==len(expected),f'Task {task}: missing or duplicate trials')
        bases={r['W1'] for r in records}
        check(len(bases)==1 and next(iter(bases))>0,f'Task {task}: inconsistent base workload')
        for r in records:
            p=r['p']; mode=r['mode']; label=f'Task {task} p={p} {mode} trial={r["trial"]}'
            check(r['task']==task and r['student']==STUDENT and r['student_id']==STUDENT_ID,label+': identity/task')
            hosts.add(r['host'])
            check(isinstance(r['pid'],int) and r['pid']>0 and r['pid'] not in r['worker_pids'],label+': parent PID')
            check(len(set(r['worker_pids']))==p and len(r['worker_usage'])==p and {u['pid'] for u in r['worker_usage']}==set(r['worker_pids']),label+': worker PIDs')
            for u in [r['parent_usage']]+r['worker_usage']:
                check(all(math.isfinite(u[k]) and u[k]>=0 for k in FIELDS) and u['ru_maxrss']>0,label+': kernel usage')
            check(r['parent_usage']['pid']==r['pid'],label+': parent usage PID')
            check(r['end_ns']>r['start_ns'] and r['wall_time_ns']==r['end_ns']-r['start_ns'],label+': clock')
            check(close(r['wall_time_ns']/1e9,r['Tp']) and r['Tp']>0,label+': wall time')
            check(all(math.isfinite(r[k]) and r[k]>=0 for k in ('Tsetup','Tparallel','Treduce')),label+': phase values')
            check(close(sum(r[k] for k in ('Tsetup','Tparallel','Treduce')),r['Tp']),label+': phase sum')
            check(close(r['alpha_p'],(r['Tsetup']+r['Treduce'])/r['Tp']),label+': alpha')
            check(close(r['Sscaled'],p-r['alpha_p']*(p-1)),label+': speedup')
            base=statistics.mean(x['Tp'] for x in records if x['p']==1 and x['mode']==mode)
            check(close(r['baseline_T1'],base) and close(r['Eweak'],base/r['Tp']),label+': efficiency')
            n=r['W1']; size=round(math.sqrt(p)*n) if task==4 else p*n
            ratio=(size/n)**2 if task==4 else p
            check(r['workload']==size and close(r['work_ratio'],ratio),label+': weak workload')
            check(re.fullmatch(r'[0-9a-f]{64}',r['sha256']) is not None,label+': SHA256 format')
            hashes.setdefault((task,p),set()).add(r['sha256'])
            intervals.append((r['timestamp_ns']-r['wall_time_ns'],r['timestamp_ns']))
            if task==4:
                check(r['particles']==size and r['timesteps']==25,label+': N-body settings')
            if task==2:
                check(r['bytes_per_worker']==8*n and r['sweeps']==40,label+': memory settings')
            rows.append(r)
    check(len(hosts)==1,'Trials are from different hosts')
    for key,values in hashes.items():
        check(len(values)==1,f'Task {key[0]}, p={key[1]}: inconsistent deterministic hashes')
    intervals.sort()
    for prev,cur in zip(intervals,intervals[1:]):
        check(cur[0]>=prev[1]-1_000_000_000,'Overlapping trial intervals')
    total=sum(r['Tp'] for r in rows)
    print(f'Student: {STUDENT} | ID: {STUDENT_ID}')
    print(f'Host: {next(iter(hosts))} | Trials: {len(rows)} | Total trial seconds: {total:.3f}')
    print('Task Mode           p Trial   W/W1        Tp(s)     alpha     Eweak    Sscaled')
    print('-'*79)
    for r in rows:
        print(f'{r["task"]:>4} {r["mode"]:<14} {r["p"]:>1} {r["trial"]:>5} {r["work_ratio"]:>7.3f} {r["Tp"]:>12.3f} {r["alpha_p"]:>9.6f} {r["Eweak"]:>9.5f} {r["Sscaled"]:>10.5f}')
    print('-'*79)
    print('All deterministic hashes consistent; Task 4 IPC/SharedMemory hashes match.')
    check(total>=5700,f'Runtime gate failed: {total:.3f}s < 5700s')
    print('PASS: all four logs, hashes, and 95-minute runtime gate.')


if __name__=='__main__':
    try:
        verify()
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f'FAIL: {e}')
        sys.exit(1)
