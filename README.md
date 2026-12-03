# Gustafson Scaling Practice Lab

**Student:** Zhaksylyk Turadil  
**Student ID:** 230103081  
**Instructor:** Sufyan Mustafa

## Objective

Measure weak scaling with 1, 2, 4 and 8 worker processes on one physical machine. The project uses only Python's standard library. Actual timings, resource counters, and chronological Git commits must be produced locally; no empirical results are bundled with the source code. Review and understand the scripts yourself before submission, in accordance with the individual-work requirement.

## Requirements and execution

- Linux or macOS, Python 3.9+ and Git. Windows users should use a Linux environment. Run on the hardware the instructor expects to verify.
- Prefer at least eight available logical CPUs and sufficient RAM (8–16 GB recommended, depending on calibrated workloads). The memory workload defaults to a ceiling of 32 Mi elements (256 MiB per worker); it deliberately fails if calibration requires more. Do not increase `GUSTAFSON_MAX_M1` unless RAM permits. Python tuple storage in Task 3 also consumes memory.
- Connect power, keep the machine awake, and close unnecessary CPU-intensive applications. Do not run the tasks in parallel. The 36 full trials alone target about 100 minutes before calibration and contention overhead. Actual duration is hardware dependent.
- Run the following in the extracted project directory:

```bash
bash run_lab.sh
```

On macOS, `caffeinate -i bash run_lab.sh` can prevent idle sleep. The script initializes Git, asks for your actual Git email if none is configured, makes the initial commit, calibrates and executes the four tasks in sequence, commits each task's real logs immediately, then verifies the results and commits the terminal output. There are six commits in total. The script does not push automatically; inspect the repository first.

## Individual tasks

| Script | Kernel | Base target | Full trials |
|---|---|---:|---:|
| `task1_mc.py` | Stratified Monte Carlo path integral, 8 Gaussian steps per sample, compensated summation; deterministic machine/worker seed; ProcessPoolExecutor | 195 s (must be 180–210 s) | 12 |
| `task2_membw.py` | Private `array('Q')`, 40 coprime pseudo-random stride read-modify-write sweeps, SHA-256 of final buffer | 150 s | 8 |
| `task3_serial_dom.py` | SHA-256 candidate generation, local filtering, parent deduplication, merge sort, cross-worker truncated-prefix collision count | 150 s | 8 |
| `task4_nbody_weak.py` | Softened all-pairs gravitational force, 25 steps; Pool.map queue serialization vs. double-buffered SharedMemory and Barrier | 160 s | 8 |

All targets are calibrated against actual full one-worker trials to within 5%. Each calibration attempt is written to a separate calibration JSONL file; only the 36 full trials count toward the 5,700-second verification gate. Calibration may take multiple iterations. The task 2 private array minimum is 32 MiB; if your processor is too slow for this minimum or the configured maximum is too small, the program will stop rather than fabricate a calibration. The memory kernel also includes Python interpreter overhead, so timings alone cannot isolate DRAM bandwidth.

## Metrics and verification

- `Tp = Tsetup + Tparallel + Treduce`; measured with `time.perf_counter_ns()`.
- `alpha_p = (Tsetup + Treduce) / Tp`. Setup includes process initialization; reduction includes final aggregation, hashing, and shutdown. Task 4's recurring IPC state reconstruction is included in the parallel-phase elapsed time, as part of the per-timestep communication overhead.
- `Eweak = mean(T1 trials for the same mode) / Tp`.
- `Sscaled = p - alpha_p * (p - 1)`.
- Tasks 1–3 use total workload `p * W1`; Task 4 uses `round(sqrt(p) * N1)` particles. Its displayed work ratio is `(N/N1)^2`, which may differ slightly from `p` due to rounding.
- Worker user/system CPU times and context-switch counts are measured as deltas around work; peak RSS is the OS high-water mark. Parent telemetry covers the full trial. Linux RSS is in KiB; macOS RSS is in bytes. PIDs, host, nanosecond clocks, and deterministic SHA-256 digests are recorded.
- The verifier checks 36 exact trial identities, phase arithmetic, efficiency and speedup formulas, worker telemetry, consistent host and digests, non-overlapping trial intervals, matching IPC/SharedMemory hashes, and at least 5,700 measured trial seconds. It cannot independently prove that a log is authentic; Git and instructor verification are additional requirements.

```bash
python3 verify_gustafson.py | tee RESULTS.txt
```

In Task 1, near-flat wall time suggests good weak scaling. In Task 2, increasing wall time may indicate memory contention (or interpreter/scheduler effects). In Task 3, centralized work can increase the serial fraction as worker count rises. In Task 4, compare the two modes at the same worker count; hashes must match, but SharedMemory is not guaranteed to outperform IPC on every system. These are hypotheses, not measured conclusions.

## Quick functional check (not for submission)

```bash
python3 task1_mc.py --smoke
python3 task2_membw.py --smoke
python3 task3_serial_dom.py --smoke
python3 task4_nbody_weak.py --smoke
```

Smoke mode never creates JSONL logs and does not count toward the time requirement.

## If execution is interrupted

Do not overwrite valid logs or rewrite Git history. Keep completed task logs and commits. If a task has incomplete logs, move its trial and calibration JSONL files to an external backup folder before restarting that task. Run the remaining task scripts manually in the original order and commit both log files after each completed task:

```bash
python3 task2_membw.py  # example: use the next unfinished task
 git add logs/task2.jsonl logs/calibration_task2.jsonl
 git commit -m 'Complete Task 2: record local benchmark telemetry'
```

After all tasks finish, use the verification command above. Only commit `RESULTS.txt` if verification passes. If the runtime gate fails or calibration cannot converge, consult the instructor before retrying; do not add sleeps, invent trials, or alter timestamps.

## Push and submit

Create an empty remote repository named `gustafson-scaling-lab` on your Git host, without a generated README. Replace the URL below with the real remote URL.

```bash
git log --format='%h %ai %s'
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/gustafson-scaling-lab.git
git push -u origin main
```

Submit the actual repository URL. The instructor expects Python sources, raw logs, chronological Git history, and the exact `RESULTS.txt` stdout—not a PDF or a Word report.
