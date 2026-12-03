"""Task 1: randomized stratified Monte Carlo path integral."""
import math
import random
from common import benchmark, pool_trial, seed, packed_hash


def kernel(worker, n):
    rng=random.Random(seed(worker))
    total=0.0; correction=0.0
    # Stratified initial condition, eight-step Gaussian random walk.
    # Kahan compensated sum reduces accumulation error.
    for i in range(n):
        x=(i+rng.random())/n
        action=0.0
        for _ in range(8):
            x += rng.gauss(0, .125)
            action += x*x*.125
        value=math.exp(-action)-correction
        new=total+value
        correction=(new-total)-value
        total=new
    return (worker,n,total)


def reduce(results):
    estimate=math.fsum(x[2] for x in results)/sum(x[1] for x in results)
    return packed_hash(results+[estimate]), {'integral_estimate':estimate}


def run(p,n,mode='default'):
    return pool_trial(p,n,kernel,reduce)


if __name__=='__main__':
    benchmark(1,run,100_000,195,3,smoke_size=100)
