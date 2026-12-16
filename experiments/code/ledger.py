"""Run a step and append a record to experiments/run-ledger.jsonl.

usage: ledger.py RUN_ID LOG_PATH PURPOSE -- CMD [ARGS...]
       ledger.py --record RUN_ID LOG_PATH PURPOSE STARTED_UTC COMPLETED_UTC EXIT_CODE CMD   (already-run step)
"""
import hashlib
import json
import os
import subprocess
import sys
import time

EXP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LEDGER = os.path.join(EXP, "run-ledger.jsonl")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def record(run_id, log, purpose, started, completed, code, cmd):
    rec = {"run_id": run_id, "command": cmd, "started_utc": started, "completed_utc": completed, "exit_code": code,
           "log_path": os.path.relpath(log, os.path.join(EXP, "..")), "log_sha256": sha(log) if os.path.exists(log) else None,
           "purpose": purpose, "status": "completed" if code == 0 else "failed"}
    with open(LEDGER, "a") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


if __name__ == "__main__":
    if sys.argv[1] == "--record":
        run_id, log, purpose, s, c, code, cmd = sys.argv[2:9]
        print(record(run_id, os.path.abspath(log), purpose, s, c, int(code), cmd))
        sys.exit(0)
    i = sys.argv.index("--")
    run_id, log, purpose = sys.argv[1:4]
    cmd = sys.argv[i + 1:]
    log = os.path.abspath(log)
    started = now()
    with open(log, "w") as f:
        code = subprocess.call(cmd, stdout=f, stderr=subprocess.STDOUT)
    rec = record(run_id, log, purpose, started, now(), code, " ".join(cmd))
    print(json.dumps(rec))
    sys.exit(code)
