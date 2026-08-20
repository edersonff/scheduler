from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

UNIT_DIR = Path.home() / ".config" / "systemd" / "user"
SCRIPT_DIR = Path.home() / ".local" / "share" / "sheol-scheduler"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def unit(name: str) -> str:
    return f"sheol-{name}"


def schedule_spec(schedule: str) -> str | None:
    parts = schedule.split()
    if parts == ["hourly"]:
        return "hourly"
    if parts[0] == "daily":
        if len(parts) != 2:
            return None
        if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", parts[1]):
            return None
        h, m = parts[1].split(":")
        return f"*-*-* {int(h):02d}:{m}:00"
    if parts[0] == "weekly":
        if len(parts) != 3:
            return None
        if parts[1] not in ("mon", "tue", "wed", "thu", "fri", "sat", "sun"):
            return None
        if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", parts[2]):
            return None
        h, m = parts[2].split(":")
        return f"{parts[1]} *-*-* {int(h):02d}:{m}:00"
    return schedule


def run(cmd: list[str]) -> tuple[int, str]:
    out = subprocess.run(cmd, capture_output=True, text=True)
    text = (out.stdout + out.stderr).strip()
    return out.returncode, text


def cmd_add(name: str, schedule: str, command: list[str]) -> dict:
    if not NAME_RE.fullmatch(name):
        return {"state": "broken", "detail": f'name "{name}" needs lowercase letters, numbers and hyphens'}
    if not command:
        return {"state": "broken", "detail": "no command given. put it after -- like: scheduler add brief daily 07:00 -- sheol use stocks+notify in out"}
    spec = schedule_spec(schedule)
    if spec is None:
        return {"state": "broken", "detail": f'schedule "{schedule}" is not one of: hourly, daily HH:MM, weekly DDD HH:MM, or a raw systemd calendar like "*:0/5"'}
    code, text = run(["systemd-analyze", "calendar", spec])
    if code != 0:
        return {"state": "broken", "detail": f'systemd rejected schedule "{schedule}" ({spec}): {text.splitlines()[0] if text else "unknown"}'}
    timer_path = UNIT_DIR / f"{unit(name)}.timer"
    if timer_path.exists():
        return {"state": "broken", "detail": f'"{name}" already exists. kill it first: scheduler kill {name}'}

    SCRIPT_DIR.mkdir(parents=True, exist_ok=True)
    UNIT_DIR.mkdir(parents=True, exist_ok=True)
    script_path = SCRIPT_DIR / f"{name}.sh"
    script_path.write_text("#!/bin/bash\n" + " ".join(shlex.quote(c) for c in command) + "\n")
    script_path.chmod(0o755)

    (UNIT_DIR / f"{unit(name)}.service").write_text(
        f"[Unit]\nDescription=sheol scheduler: {name}\n\n[Service]\nType=oneshot\nExecStart=/bin/bash {shlex.quote(str(script_path))}\n"
    )
    timer_path.write_text(
        f"[Unit]\nDescription=sheol scheduler: {name}\n\n[Timer]\nOnCalendar={spec}\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n"
    )
    code, text = run(["systemctl", "--user", "daemon-reload"])
    if code != 0:
        return {"state": "broken", "detail": f"daemon-reload failed: {text}"}
    code, text = run(["systemctl", "--user", "enable", "--now", f"{unit(name)}.timer"])
    if code != 0:
        return {"state": "broken", "detail": f"could not start the timer: {text}"}
    next_run = _next_run(name)
    return {"state": "done", "detail": f'"{name}" runs on {spec}. next: {next_run or "see scheduler list"}'}


def _next_run(name: str) -> str:
    code, text = run(["systemctl", "--user", "show", f"{unit(name)}.timer", "-p", "NextElapseUSecRealtime", "--value"])
    return text.splitlines()[0] if code == 0 and text.strip() else ""


def cmd_list() -> dict:
    code, text = run(["systemctl", "--user", "list-timers", "--all", "--no-legend", "sheol-*.timer"])
    names = sorted(set(m.removeprefix("sheol-").removesuffix(".timer") for m in re.findall(r"sheol-\S+\.timer", text)))
    rows = []
    for name in names:
        code, text = run(["systemctl", "--user", "show", f"{unit(name)}.timer", "-p", "NextElapseUSecRealtime", "-p", "LastTriggerUSec", "--value"])
        vals = text.splitlines()
        rows.append({
            "timer": name,
            "next": vals[0].strip() if len(vals) > 0 and vals[0].strip() else "",
            "last": vals[1].strip() if len(vals) > 1 and vals[1].strip() and "0" != vals[1].strip() else "",
        })
    return {"state": "done", "timers": rows}


def cmd_logs(name: str, lines: int) -> dict:
    code, text = run(["journalctl", "--user", "-u", f"{unit(name)}.service", "-n", str(lines), "--no-pager"])
    if "No journal files" in text or code != 0:
        return {"state": "broken", "detail": f"no logs for \"{name}\": {text.splitlines()[0] if text else 'unknown'}"}
    return {"state": "done", "logs": text}


def cmd_kill(name: str) -> dict:
    timer_path = UNIT_DIR / f"{unit(name)}.timer"
    if not timer_path.exists() and not (SCRIPT_DIR / f"{name}.sh").exists():
        return {"state": "broken", "detail": f'no scheduler job named "{name}"'}
    run(["systemctl", "--user", "disable", "--now", f"{unit(name)}.timer"])
    for p in (timer_path, UNIT_DIR / f"{unit(name)}.service", SCRIPT_DIR / f"{name}.sh"):
        p.unlink(missing_ok=True)
    run(["systemctl", "--user", "daemon-reload"])
    return {"state": "done", "detail": f'"{name}" removed'}


USAGE = """scheduler add <name> <schedule> -- <command>   register a recurring command
scheduler list                                 what is registered and when it runs next
scheduler logs <name> [-n 50]                  the last runs of one job
scheduler kill <name>                          remove a job
schedules: hourly, daily 07:00, weekly mon 07:00, or a raw systemd calendar like *:0/5"""


def main() -> int:
    args = sys.argv[1:]
    use_json = "--json" in args
    clean = [a for a in args if a != "--json"]

    if not clean:
        print(USAGE, file=sys.stderr)
        return 1
    if clean[0] in ("-h", "--help"):
        print(USAGE)
        return 0

    op = clean[0]
    if op == "add":
        if "--" not in clean:
            result = {"state": "broken", "detail": "no -- before the command. like: scheduler add brief daily 07:00 -- sheol use stocks+notify in out"}
        else:
            split = clean.index("--")
            head, command = clean[1:split], clean[split + 1:]
            result = cmd_add(head[0], head[1], command) if len(head) >= 2 else {"state": "broken", "detail": "add needs a name and a schedule: scheduler add <name> <schedule> -- <command>"}
    elif op == "list":
        result = cmd_list()
    elif op == "logs":
        if len(clean) < 2:
            result = {"state": "broken", "detail": "logs needs a name: scheduler logs <name>"}
        else:
            n = 50
            if "-n" in clean:
                i = clean.index("-n")
                if i + 1 < len(clean):
                    n = int(clean[i + 1])
            result = cmd_logs(clean[1], n)
    elif op == "kill":
        result = cmd_kill(clean[1]) if len(clean) >= 2 else {"state": "broken", "detail": "kill needs a name: scheduler kill <name>"}
    else:
        result = {"state": "broken", "detail": f'unknown operation "{op}". use add, list, logs or kill'}

    if use_json:
        print(json.dumps(result, default=str))
    elif result["state"] == "done":
        if "logs" in result:
            print(result["logs"])
        elif "timers" in result:
            for t in result["timers"]:
                print(f"{t['timer']:<24} next: {t['next']:<20} last: {t['last'] or 'never'}")
            if not result["timers"]:
                print("nothing scheduled yet. add one: scheduler add brief daily 07:00 -- sheol use stocks+notify in out")
        else:
            print(result["detail"])
    else:
        print(f"broken: {result['detail']}")
    return 0 if result["state"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
