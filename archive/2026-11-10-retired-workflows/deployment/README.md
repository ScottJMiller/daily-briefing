# User service deployment

Production uses the [source-pack workflow](../docs/source-workflow.md). The daily timer starts at **10:30 America/New_York**, captures mail/articles, updates the source library and publishes original-text Notebook packs. It makes no summarization or TTS calls.

`briefing schedule preview` writes units to git-ignored `deployment/systemd/`. Definitions live in `briefing/automation.py`. `briefing schedule install` validates, privately backs up old units and installs the daily/event definitions. It enables **only the daily timer** and disables the former event timer; events are captured with daily sources. Other jobs/cron entries are untouched.

```bash
.venv/bin/briefing schedule preview
.venv/bin/briefing schedule install
.venv/bin/briefing schedule status
systemctl --user status daily-briefing-daily.timer
journalctl --user -u daily-briefing-daily.service
```

The former `daily-briefing-web.service` is stopped and disabled. Port 8765 is retired; browser startup is rejected in source-pack mode. Prior browser/audio code and exports remain for historical inspection. Schedule installation does not reinstall the web service.

The machine must be awake and the user service manager available. The persistent timer can catch a missed start when availability returns; Thunderbird must have synchronized. Scheduling follows New York daylight saving time rather than a fixed UTC offset.
