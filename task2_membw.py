"""Task 2: private uint64 buffers, 40 stride read/modify/write sweeps."""
from array import array
import hashlib
import math
import os
from common import benchmark, pool_trial, seed, packed_hash, MASK


def kernel(worker,n):
    s=seed(worker)&MASK
    a=array('Q',[0])*n
    for i in range(n):
        a[i]=(s+i*0x9E3779B97F4A7C15)&MASK
    for sweep in range(40):
        # Coprime stride guarantees every array element is visited once.
        stride=1+((s+2*sweep+1)%min(n,257))
        while math.gcd(stride,n)!=1:
            stride+=1
        j=(s+sweep*31)%n
        salt=(s+sweep*0xD6E8FEB86659FD93)&MASK
        for _ in range(n):
            v=a[j]
            a[j]=((v ^ (v>>17))+salt)&MASK
            j+=stride
            if j>=n:
                j%=n
    h=hashlib.sha256(memoryview(a).cast('B')).hexdigest()
    return worker,n,h


def reduce(results):
    return packed_hash(results), {'bytes_per_worker':8*results[0][1], 'sweeps':40}


def run(p,n,mode='default'):
    return pool_trial(p,n,kernel,reduce)


if __name__=='__main__':
    # 32 MiB minimum per worker, configurable ceiling to avoid runaway allocation.
    benchmark(2,run,4_194_304,150,2,minimum=4_194_304,
              maximum=int(os.environ.get('GUSTAFSON_MAX_M1','33554432')),smoke_size=128)
