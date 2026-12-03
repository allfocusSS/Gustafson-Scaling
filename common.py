"""Shared benchmark machinery. Standard library only."""
import argparse
import concurrent.futures as cf
import hashlib
import json
import math
import multiprocessing as mp
import os
import resource
import statistics
import sys
import time
from pathlib import Path

STUDENT = 'Zhaksylyk Turadil'
STUDENT_ID = '230103081'
ROOT = Path(__file__).resolve().parent
WORKERS = (1, 2, 4, 8)
CTX = mp.get_context('spawn')
FIELDS = ('ru_utime','ru_stime','ru_maxrss','ru_nvcsw','ru_nivcsw')
MASK = (1 << 64) - 1


def clock():
    return time.perf_counter_ns()


def snapshot():
    r = resource.getrusage(resource.RUSAGE_SELF)
    return {k: getattr(r, k) for k in FIELDS}


def telemetry(before):
    after = snapshot()
    return {'pid': os.getpid(), **{k: after[k] if k == 'ru_maxrss' else after[k]-before[k] for k in FIELDS}}


def identity():
    try:
        login = os.getlogin()
    except OSError:
        import getpass
        login = getpass.getuser()
    return os.uname().nodename, login


def seed(worker):
    host, login = identity()
    return int(hashlib.sha256(f'{host}:{login}:{worker}'.encode()).hexdigest(), 16)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def packed_hash(values):
    h = hashlib.sha256()
    for item in values:
        h.update(repr(item).encode('ascii') + b'\n')
    return h.hexdigest()


_GATE = None

def init_pool(gate):
    global _GATE
    _GATE = gate


def ready(i):
    _GATE.wait(timeout=120)
    return os.getpid()


def work_call(fn, args):
    _GATE.wait(timeout=120)
    before = snapshot()
    result = fn(*args)
    return result, telemetry(before)


def pool_trial(p, size, kernel, reducer):
    start = clock(); parent = snapshot()
    with cf.ProcessPoolExecutor(max_workers=p, mp_context=CTX, initializer=init_pool,
                                initargs=(CTX.Barrier(p),)) as pool:
        warm = [pool.submit(ready, i) for i in range(p)]
        pids = [f.result() for f in warm]
        setup_end = clock()
        fs = [pool.submit(work_call, kernel, (i, size)) for i in range(p)]
        outputs = [f.result() for f in fs]
        parallel_end = clock()
        results = [x[0] for x in outputs]
        workers = [x[1] for x in outputs]
        final, extra = reducer(results)
    end = clock()
    assert set(pids) == {x['pid'] for x in workers}
    return record(start, setup_end, parallel_end, end, parent, workers, final, extra)


def record(start, setup_end, parallel_end, end, parent, workers, final, extra=None):
    total = (end-start)/1e9
    setup = (setup_end-start)/1e9
    parallel = (parallel_end-setup_end)/1e9
    reduce = (end-parallel_end)/1e9
    return {'student': STUDENT, 'student_id': STUDENT_ID, 'host': identity()[0],
            'cpu_count': os.cpu_count(), 'rss_unit': 'bytes' if sys.platform == 'darwin' else 'KiB',
            'pid': os.getpid(), 'worker_pids': sorted({w['pid'] for w in workers}),
            'start_ns': start, 'end_ns': end, 'wall_time_ns': end-start,
            'timestamp_ns': time.time_ns(), 'Tp': total, 'Tsetup': setup,
            'Tparallel': parallel, 'Treduce': reduce, 'alpha_p': (setup+reduce)/total,
            'parent_usage': telemetry(parent), 'worker_usage': workers,
            'sha256': final, **(extra or {})}


def calibrate(run, initial, target, exponent=1, tolerance=.05, minimum=1, maximum=None, calibration_path=None):
    n = initial
    for attempt in range(12):
        r = run(1, n)
        elapsed = r['Tp']
        if calibration_path is not None:
            append_row(calibration_path, {**r, 'calibration_attempt': attempt+1, 'candidate_W1': n, 'target_seconds': target})
        print(f'Calibration {attempt+1}: workload={n:,}; measured={elapsed:.3f}s; target={target}s', flush=True)
        if abs(elapsed-target) <= target*tolerance:
            return n
        ratio = (target/max(elapsed, .001))**(1/exponent)
        new = max(minimum, int(round(n*min(12, max(.1,ratio)))))
        if maximum is not None and new > maximum:
            raise RuntimeError(f'Calibration requires {new:,} units, exceeding safe configured maximum {maximum:,}. Use hardware with enough memory.')
        if new == n:
            break
        n = new
    raise RuntimeError('Calibration did not converge. Close other CPU-intensive programs and retry.')


def append_row(path, row):
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(row, sort_keys=True, allow_nan=False)+'\n')
        f.flush(); os.fsync(f.fileno())


def benchmark(task, run, initial, target, repeats, exponent=1, modes=('default',), minimum=1, maximum=None, smoke_size=16):
    parser = argparse.ArgumentParser(description=f'Gustafson Task {task}')
    parser.add_argument('--smoke', action='store_true', help='Quick functional test; never writes submission logs')
    args = parser.parse_args()
    if args.smoke:
        for mode in modes:
            r = run(2, smoke_size, mode)
            print(f'SMOKE task={task} mode={mode}: {r["Tp"]:.3f}s {r["sha256"]}')
        return
    path = ROOT/'logs'/f'task{task}.jsonl'
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        raise SystemExit(f'{path} already exists. Preserve previous results before starting a new experiment.')
    calibration_path = path.parent/f'calibration_task{task}.jsonl'
    if calibration_path.exists():
        raise SystemExit(f'{calibration_path} already exists. Preserve previous calibration before retrying.')
    base = calibrate(lambda p,n: run(p,n,modes[0]), initial, target, exponent, minimum=minimum, maximum=maximum, calibration_path=calibration_path)
    baseline = {}
    for p in WORKERS:
        for mode in modes:
            group=[]
            for trial in range(1,repeats+1):
                size = int(round(math.sqrt(p)*base)) if task == 4 else base
                r = run(p,size,mode)
                r.update(task=task, mode=mode, p=p, trial=trial, W1=base,
                         workload=size if task==4 else size*p, per_worker_workload=size,
                         work_ratio=(size/base)**2 if task==4 else p)
                r['Sscaled'] = p-r['alpha_p']*(p-1)
                group.append(r)
                print(f'Task {task} {mode} p={p} trial={trial}: {r["Tp"]:.3f}s, alpha={r["alpha_p"]:.6f}', flush=True)
            if p==1:
                baseline[mode]=statistics.mean(x['Tp'] for x in group)
            for r in group:
                r['Eweak']=baseline[mode]/r['Tp']
                r['baseline_T1']=baseline[mode]
                append_row(path,r)
    print(f'Completed: {path}', flush=True)
