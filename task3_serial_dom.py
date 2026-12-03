"""Task 3: candidate extraction and central collision correlation."""
import hashlib
import heapq
import struct
from common import benchmark, pool_trial, seed, packed_hash, MASK


def kernel(worker,n):
    prefix=struct.pack('>Q',seed(worker)&MASK)
    candidates=[]
    for i in range(n):
        h=hashlib.sha256(prefix+struct.pack('>Q',i)).digest()
        for _ in range(7):
            h=hashlib.sha256(h).digest()
        # Retain 1/256 of candidates; truncated 16-bit keys allow collisions.
        if h[2]==0:
            candidates.append((int.from_bytes(h[:2],'big'), int.from_bytes(h[3:11],'big'),worker,i))
    return candidates


def reduce(results):
    unique=set()
    for batch in results:
        unique.update(batch)
    # Parent-only merge sort: sort bounded runs, then deterministic k-way merge.
    runs=[]; chunk=[]
    for item in unique:
        chunk.append(item)
        if len(chunk)==4096:
            runs.append(sorted(chunk)); chunk=[]
    if chunk:
        runs.append(sorted(chunk))
    del unique
    h=hashlib.sha256(); previous=None; counts={}; pairs=0; num=0
    for key, fingerprint, worker, index in heapq.merge(*runs):
        if previous!=key:
            counts={}; previous=key
        # Count same-prefix pairs from distinct workers, without materializing pairs.
        pairs+=sum(counts.values())-counts.get(worker,0)
        counts[worker]=counts.get(worker,0)+1
        h.update(struct.pack('>HQQQ',key,fingerprint,worker,index)); num+=1
    h.update(str(pairs).encode())
    return h.hexdigest(), {'retained_candidates':num, 'cross_worker_collision_pairs':pairs}


def run(p,n,mode='default'):
    return pool_trial(p,n,kernel,reduce)


if __name__=='__main__':
    benchmark(3,run,100_000,150,2,smoke_size=4096)
