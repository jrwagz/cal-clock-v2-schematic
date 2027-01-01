"""hunt.py NODE ROUTE_JS IN_DIR OUT_DIR SECONDS PARALLEL [LIMIT]: run the boards again and again, keep everything of a run that does not end."""
import hashlib, subprocess, sys, tempfile, threading, time, shutil, itertools, collections
from pathlib import Path
node, js, ind, outd, secs, par = sys.argv[1:7]
limit = float(sys.argv[7]) if len(sys.argv) > 7 else 25
ind, outd = Path(ind), Path(outd); outd.mkdir(parents=True, exist_ok=True)
boards = itertools.cycle(sorted(p for p in ind.glob("*.json") if p.stem.isdigit()))
lock, end = threading.Lock(), time.time() + float(secs)
runs, slow, sums, longest = collections.Counter(), [], collections.defaultdict(collections.Counter), collections.Counter()
def sh(*a, t=60):
    try: p = subprocess.run(a, capture_output=True, text=True, timeout=t); return p.stdout + p.stderr
    except Exception as e: return repr(e)
def look(pid):
    if sys.platform == "darwin":
        return sh("ps", "-M", "-p", str(pid)) + sh("sample", str(pid), "2")
    s = sh("bash", "-c", f"for i in 1 2; do for t in /proc/{pid}/task/*; do echo $t $(cut -d' ' -f2,3,14,15 $t/stat) $(sudo cat $t/wchan); done; sleep 2; done")
    return s + sh("sudo", "gdb", "-p", str(pid), "-batch", "-ex", "set pagination off", "-ex", "thread apply all bt 40")
def work():
    while time.time() < end:
        with lock: b = next(boards)
        with tempfile.TemporaryDirectory() as t:
            o, log = Path(t) / "o.json", Path(t) / "log"
            t0 = time.time()
            with open(log, "w") as f: p = subprocess.Popen([node, js, str(b), str(o), str(ind / "o.json")], stdout=f, stderr=f)
            try: p.wait(limit)
            except subprocess.TimeoutExpired:
                text = f"board {b.stem} pid {p.pid} result written: {o.exists()}\n--- stdout\n{log.read_text()}\n--- threads\n{look(p.pid)}"
                p.kill(); p.wait()
                with lock:
                    slow.append(b.stem); (outd / f"{b.stem}-{len(slow)}.txt").write_text(text)
                    print("DID NOT END", text, flush=True)
            dt = time.time() - t0
            with lock:
                runs[b.stem] += 1; longest[b.stem] = max(longest[b.stem], round(dt, 1))
                if p.returncode in (0, 1): sums[b.stem][(p.returncode, hashlib.md5(o.read_bytes()).hexdigest()[:8])] += 1
                elif p.returncode != -9: print("EXIT", p.returncode, b.stem, log.read_text()[-2000:], flush=True)
ts = [threading.Thread(target=work) for _ in range(int(par))]
[t.start() for t in ts]; [t.join() for t in ts]
print("runs", sum(runs.values()), "boards", len(runs), "did not end", len(slow), slow, "more than one result", [k for k, v in sums.items() if len(v) > 1], "longest", longest.most_common(3))
