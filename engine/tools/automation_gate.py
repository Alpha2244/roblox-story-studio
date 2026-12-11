"""Decides if a scheduled workflow may act now.   python tools/automation_gate.py generate|publish [--force]
Reads config/automation.json. Prints the decision and writes run=true|false (and platforms=...) to $GITHUB_OUTPUT.
--force skips only the clock check (manual test runs); the on/off flags are never skipped."""
import datetime, json, os, sys
try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None

root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
cfg = json.load(open(os.path.join(root, "config", "automation.json"), encoding="utf-8"))
mode = sys.argv[1]; force = "--force" in sys.argv
tz = ZoneInfo(cfg.get("audience_timezone", "UTC")) if ZoneInfo else datetime.timezone.utc
hour = datetime.datetime.now(tz).hour


def out(run, why, platforms=""):
    print(("RUN: " if run else "SKIP: ") + why)
    p = os.environ.get("GITHUB_OUTPUT")
    if p:
        with open(p, "a") as f:
            f.write(f"run={'true' if run else 'false'}\nplatforms={platforms}\n")
    sys.exit(0)


if mode == "generate":
    if not cfg.get("schedule_enabled"):
        out(False, "schedule_enabled is false in config/automation.json")
    if not force and hour not in cfg.get("generate_hours_local", []):
        out(False, f"local hour {hour} is not a generate hour {cfg.get('generate_hours_local')}")
    out(True, f"generate at local hour {hour}")
if mode == "publish":
    if not cfg.get("upload_enabled"):
        out(False, "upload_enabled is false in config/automation.json")
    live = [n for n, p in cfg.get("platforms", {}).items() if p.get("enabled") and (force or hour in p.get("peak_hours_local", []))]
    if not live:
        out(False, f"no enabled platform is at a peak hour (local hour {hour})")
    out(True, f"publish to {live} at local hour {hour}", ",".join(live))
out(False, "unknown mode")
