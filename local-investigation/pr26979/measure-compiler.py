"""Record compiler process memory via procfs and child rusage."""
import argparse
import json
from pathlib import Path
import resource
import subprocess
import sys
import time


def read(path):
    try:
        return path.read_text()
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--object", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[0] == "--" else args.command
    start = time.monotonic()
    with args.result.with_suffix(".log").open("w") as output:
        proc = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT)
        parent = Path("/proc") / str(proc.pid)
        peaks = {}
        while proc.poll() is None:
            child_ids = read(parent / "task" / str(proc.pid) / "children").split()
            for pid in child_ids:
                child = Path("/proc") / pid
                status = dict(line.split(":", 1) for line in read(child / "status").splitlines())
                name = status.get("Name", "").strip()
                if name != "cc1plus":
                    continue
                sample = peaks.setdefault(pid, {"name": name, "limits": read(child / "limits")})
                for key in ("VmPeak", "VmSize", "VmHWM", "VmRSS", "VmSwap"):
                    value = int(status.get(key, "0").split()[0])
                    sample[key] = max(sample.get(key, 0), value)
                maps = read(child / "maps")
                if maps and sample["VmSize"] > sample.get("mapped_at_kib", 0):
                    args.result.with_suffix(".maps").write_text(maps)
                    sample["mapped_at_kib"] = sample["VmSize"]
            time.sleep(0.05)
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    result = {
        "command": command,
        "returncode": proc.returncode,
        "wall_seconds": time.monotonic() - start,
        "user_seconds": usage.ru_utime,
        "system_seconds": usage.ru_stime,
        "max_rss_kib": usage.ru_maxrss,
        "object_bytes": args.object.stat().st_size if args.object.exists() else None,
        "cc1plus_proc_kib": peaks,
    }
    args.result.write_text(json.dumps(result, indent=2) + "\n")
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
