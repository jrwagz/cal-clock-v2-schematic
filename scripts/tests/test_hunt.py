"""Issue 185, never to be merged: run the three boards in a loop and keep everything of a run that does not end."""
import shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Hunt(unittest.TestCase):
    def test_hunt(self):
        sh = lambda *a: subprocess.run(a, check=True)
        sh("bash", "-c", "(sudo apt-get update -q && sudo apt-get install -qy gdb) > /dev/null 2>&1; node -v; which node gdb; nproc; uname -r; grep -m1 'model name' /proc/cpuinfo")
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "in").mkdir()
            sh(sys.executable, HERE / "gen.py", f"{t}/in")
            tight = ["--max-old-space-size=11", "--stress-maglev"]
            R = HERE.parent / "routing"
            ps = [subprocess.Popen([sys.executable, HERE / "ab.py", shutil.which("node"), R / js, "200", "6", f"{t}/in", *fl]) for js, fl in (("route.js", tight), ("route_new.js", tight), ("route.js", []))]
            [p.wait() for p in ps]
