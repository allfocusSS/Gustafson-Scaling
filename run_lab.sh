#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ -e .git || -e logs/task1.jsonl || -e logs/task2.jsonl || -e logs/task3.jsonl || -e logs/task4.jsonl ]]; then
  echo 'Existing repository or logs detected. See README for manual continuation.' >&2
  exit 1
fi
mkdir -p logs
git init
git config user.name 'Zhaksylyk Turadil'
if ! git config user.email >/dev/null; then
  read -r -p 'Enter your actual Git email: ' git_email
  git config user.email "$git_email"
fi
git add .gitignore README.md common.py task*.py verify_gustafson.py run_lab.sh logs/.gitkeep
git commit -m 'Initialize Gustafson scaling lab'
for task in task1_mc task2_membw task3_serial_dom task4_nbody_weak; do
  python3 "$task.py"
  number="${task:4:1}"
  git add "logs/task${number}.jsonl" "logs/calibration_task${number}.jsonl"
  git commit -m "Complete Task ${number}: record local benchmark telemetry"
done
python3 verify_gustafson.py | tee RESULTS.txt
git add RESULTS.txt
git commit -m 'Verify all trials and capture terminal results'
git log --format='%h %ai %s'
