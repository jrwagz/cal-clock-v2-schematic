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
            sh(sys.executable, HERE / "hunt.py", shutil.which("node"), HERE.parent / "routing/route.js", f"{t}/in", f"{t}/out", "215", "3", "12")
