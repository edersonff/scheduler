# scheduler

registers recurring commands as systemd timers — add, list, logs, kill, one line each.

## run it

```
scheduler add brief daily 07:00 -- sheol use stocks+notify in.txt out.txt
scheduler list
scheduler logs brief
scheduler kill brief
```

## schedules

- `hourly`
- `daily 07:00`
- `weekly mon 07:00`
- raw systemd calendar: `*:0/5` (every 5 minutes), `mon,fri 09:00`, anything `systemd-analyze calendar` accepts

## how it works

writes a service + timer pair into `~/.config/systemd/user/` and a wrapper script into `~/.local/share/sheol-scheduler/`, then enables the timer. `Persistent=true` means a job missed while the machine was off runs at next boot. logs land in the journal: `scheduler logs <name>` reads them.

## what it needs

- linux with systemd (user session)
- python >= 3.10, stdlib only

## what breaks

- name already exists: `broken: "brief" already exists. kill it first: scheduler kill brief`, exit 1
- bad schedule: `broken: systemd rejected schedule ...`, exit 1 — caught before anything is written
- no systemd (mac, windows, containers): systemd itself reports missing, exit 1. on mac use launchd, elsewhere use cron
- machine off at fire time: job runs at next boot (Persistent=true)

## note

timers run only while you are logged in unless linger is on: `sudo loginctl enable-linger $USER` makes them survive logout.
