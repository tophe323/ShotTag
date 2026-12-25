"""The check. Run:  check.bat   (or: python check.py "a note")
Passes only if every test passes. A skipped test counts as a failure.
Every full run is appended to docs/check_history.md.

On GitHub's computers (no NVIDIA card, none of your photos): check.py --on-github. The tests named in
tests/not_on_github.txt are left out and listed in the result, the model tests run on the processor,
and everything else is as strict."""
import datetime, os, subprocess, sys, xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
py = ROOT / ".venv" / "Scripts" / "python.exe"
log = ROOT / "docs" / "check_history.md"
xml = ROOT / "docs" / ".last_check.xml"
on_github = "--on-github" in sys.argv
label = " ".join(a for a in sys.argv[1:] if a != "--on-github") or "(no note)"
left_out, deselect, env = [], [], dict(os.environ)
if on_github:
    env["SHOTTAG_CHECK_ON_CPU"] = "1"
    names = [r.split(" | ") for r in (ROOT / "tests" / "not_on_github.txt").read_text(encoding="utf-8").splitlines()
             if r and not r.startswith("#")]
    seen = subprocess.run([str(py), "-m", "pytest", "tests", "--collect-only", "-q", "-p", "no:cacheprovider"], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.splitlines()
    for name, why in names:
        hits = [t for t in seen if t == name or name.endswith("[") and t.startswith(name)]
        if not hits:
            sys.exit(f"tests/not_on_github.txt names a test that does not exist: {name}")
        left_out += [(t, why) for t in hits]
        deselect += ["--deselect", name]
start = datetime.datetime.now()
xml.unlink(missing_ok=True)     # never read an earlier run's results
full_log = ROOT / "docs" / ".last_check.log"     # pytest's whole output: a native crash leaves its stack here
with open(full_log, "w", encoding="utf-8", errors="replace") as out:
    proc = subprocess.Popen([str(py if py.exists() else sys.executable), "-X", "faulthandler", "-m", "pytest", "tests",
                             "-q", "--tb=short", "-p", "no:cacheprovider", f"--junitxml={xml}", "-o", "junit_family=xunit2",
                             "--durations=15", *deselect], env=env, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace")
    for line in proc.stdout:
        sys.stdout.write(line)
        sys.stdout.flush()
        out.write(line)
        out.flush()
    r = proc
    r.returncode = proc.wait()
if xml.exists():
    s = ET.parse(xml).getroot()
    s = s if s.tag == "testsuite" else s[0]
    n, f, e, sk = [int(s.get(k)) for k in ("tests", "failures", "errors", "skipped")]
else:       # pytest itself stopped (a crash) before writing any results
    n, f, e, sk = 0, 0, 1, 0
    label += f" (pytest stopped with code {r.returncode}, no results; output in docs/.last_check.log)"
ok = r.returncode == 0 and n > 0 and f == 0 and e == 0 and sk == 0
took = (datetime.datetime.now() - start).seconds / 60
line = (f"| {start:%Y-%m-%d %H:%M} | {took:.1f} min | {n} | {n - f - e - sk} | "
        f"{f + e} | {sk} | {'PASS' if ok else 'FAIL'} | {label} |\n")
if not log.exists():
    log.write_text("# Every run of the check\n\n| When | Took | Tests | Passed | Failed | Skipped | Result | Note |\n"
                   "|---|---|---|---|---|---|---|---|\n", encoding="utf-8")
with open(log, "a", encoding="utf-8") as h:
    h.write(line)
print(f"\nCHECK {'PASSED' if ok else 'FAILED'}: {n - f - e - sk} of {n} passed, {f + e} failed, {sk} skipped"
      + (f", EXCEPT {len(left_out)} tests that did not run here (not a full pass):" if on_github else ""))
for name, why in left_out:
    print(f"  not run: {name}: {why}")
sys.exit(0 if ok else 1)
