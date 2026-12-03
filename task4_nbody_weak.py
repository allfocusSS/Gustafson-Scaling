"""Task 4: 25-step softened gravitational N-body with identical math in both IPC modes."""
from array import array
import math
import random
from multiprocessing.shared_memory import SharedMemory
import common
from common import CTX, clock, snapshot, telemetry, record, digest, seed, benchmark

STEPS=25
DT=.001
SOFT=.01


def initial(n):
    rng=random.Random(seed(0))
    return array('d',(rng.uniform(-1,1) if j%4<2 else rng.uniform(-.01,.01) for j in range(4*n)))


def bounds(n,p,i):
    return n*i//p,n*(i+1)//p


def update(src,dst,lo,hi,n,offset=0):
    for i in range(lo,hi):
        q=4*i; x,y,vx,vy=src[q],src[q+1],src[q+2],src[q+3]
        ax=ay=0.0
        for j in range(n):
            if j==i:
                continue
            dx=src[4*j]-x; dy=src[4*j+1]-y
            d2=dx*dx+dy*dy+SOFT
            inv=1.0/(d2*math.sqrt(d2))
            ax+=dx*inv; ay+=dy*inv
        vx+=DT*ax/n; vy+=DT*ay/n
        k=q-offset
        dst[k]=x+DT*vx; dst[k+1]=y+DT*vy; dst[k+2]=vx; dst[k+3]=vy


def ipc_work(args):
    src,lo,hi,n=args
    common._GATE.wait(timeout=600)
    before=snapshot()
    dst=array('d',[0.0])*(4*(hi-lo))
    update(src,dst,lo,hi,n,4*lo)
    return lo,dst,telemetry(before)


def combine_usage(stats,u):
    pid=u['pid']
    if pid not in stats:
        stats[pid]=u.copy(); return
    for k in common.FIELDS:
        stats[pid][k]=max(stats[pid][k],u[k]) if k=='ru_maxrss' else stats[pid][k]+u[k]


def ipc(p,n):
    start=clock(); parent=snapshot(); state=initial(n); stats={}
    with CTX.Pool(p,initializer=common.init_pool,initargs=(CTX.Barrier(p),)) as pool:
        pids=pool.map(common.ready,range(p),chunksize=1)
        setup_end=clock()
        for _ in range(STEPS):
            parts=pool.map(ipc_work,[(state,*bounds(n,p,i),n) for i in range(p)],chunksize=1)
            for lo,chunk,u in parts:
                combine_usage(stats,u)
            state=array('d')
            for lo,chunk,u in sorted(parts,key=lambda x:x[0]):
                state.extend(chunk)
        parallel_end=clock()
        final=digest(state.tobytes())
        pool.close(); pool.join()
    end=clock()
    assert set(pids)==set(stats)
    return record(start,setup_end,parallel_end,end,parent,list(stats.values()),final,{'particles':n,'timesteps':STEPS})


def shm_worker(name,n,p,i,barrier,go,queue):
    shm=SharedMemory(name=name)
    view=shm.buf.cast('d'); width=4*n
    lo,hi=bounds(n,p,i)
    try:
        queue.put(('ready',i))
        if not go.wait(120):
            raise RuntimeError('Startup timed out')
        before=snapshot()
        for step in range(STEPS):
            a=(step%2)*width; b=((step+1)%2)*width
            src=view[a:a+width]; dst=view[b:b+width]
            try:
                update(src,dst,lo,hi,n)
            finally:
                src.release(); dst.release()
            # All writers finish before the buffers swap for the next step.
            barrier.wait(timeout=600)
        queue.put(('done',telemetry(before)))
    except BaseException as e:
        barrier.abort(); queue.put(('error',repr(e))); raise
    finally:
        view.release(); shm.close()


def shared(p,n):
    start=clock(); parent=snapshot(); state=initial(n)
    shm=SharedMemory(create=True,size=2*len(state)*8)
    queue=CTX.Queue(); go=CTX.Event(); barrier=CTX.Barrier(p)
    processes=[]
    try:
        shm.buf[:len(state)*8]=state.tobytes()
        for i in range(p):
            proc=CTX.Process(target=shm_worker,args=(shm.name,n,p,i,barrier,go,queue))
            proc.start(); processes.append(proc)
        for _ in range(p):
            kind,val=queue.get(timeout=120)
            if kind!='ready': raise RuntimeError(val)
        setup_end=clock(); go.set(); stats=[]
        for _ in range(p):
            kind,val=queue.get(timeout=7200)
            if kind!='done': raise RuntimeError(val)
            stats.append(val)
        parallel_end=clock()
        for proc in processes:
            proc.join(timeout=30)
            if proc.exitcode!=0: raise RuntimeError(f'Worker {proc.pid} failed')
        width=len(state)*8; offset=(STEPS%2)*width
        final=digest(bytes(shm.buf[offset:offset+width]))
    finally:
        for proc in processes:
            if proc.is_alive(): proc.terminate(); proc.join()
        queue.close(); queue.join_thread(); shm.close(); shm.unlink()
    end=clock()
    return record(start,setup_end,parallel_end,end,parent,stats,final,{'particles':n,'timesteps':STEPS})


def run(p,n,mode='ipc'):
    return ipc(p,n) if mode=='ipc' else shared(p,n)


if __name__=='__main__':
    benchmark(4,run,150,160,1,exponent=2,modes=('ipc','shared_memory'),smoke_size=16)
