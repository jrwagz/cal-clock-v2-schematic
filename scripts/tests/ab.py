"""ab.py NODE ROUTE_JS SECONDS LIMIT IN_DIR flag...: board 132 with one round, again and again."""
import json, re, subprocess, sys, tempfile, time
node, js, secs, lim, ind, *fl = sys.argv[1:]
t = tempfile.mkdtemp(); json.dump(json.load(open(f"{ind}/o.json")) | {"rounds": 1}, open(f"{t}/o.json", "w"))
runs = hung = 0; codes = {}; end = time.time() + float(secs)
while time.time() < end:
    runs += 1
    with open(f"{t}/log", "w+") as f:
        p = subprocess.Popen([node, *fl, js, f"{ind}/132.json", f"{t}/t.json", f"{t}/o.json"], stdout=f, stderr=f)
        try: p.wait(float(lim))
        except subprocess.TimeoutExpired:
            hung += 1; f.seek(0); text = f.read()
            if hung < 3:
                s = subprocess.run(["sudo", "gdb", "-p", str(p.pid), "-batch", "-ex", "set pagination off", "-ex", "thread apply all bt 30"], capture_output=True, text=True).stdout
                print("HUNG", js[-12:], fl, "\n" + text + "\n" + "\n".join(x[:170] for x in s.splitlines() if re.match(r"Thread|#", x)), flush=True)
            p.kill(); p.wait()
    codes[p.returncode] = codes.get(p.returncode, 0) + 1
print("RESULT", js[-12:], fl, "runs", runs, "hung", hung, codes, flush=True)
