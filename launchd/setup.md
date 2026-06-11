# Tool Radar Scheduler Setup (launchd)

Two launchd jobs run the radar on schedule:

- **Pipeline** -- daily 7:00am ET. Scrapes sources, enriches with Claude, inserts new findings into Supabase.
- **Digest** -- Mondays 9:00am ET. Reads the past week of vendors, generates the editorial lead, posts to Slack.

Both jobs run on your Mac. No hosting required. Mirror of the lizzie-report Friday auto-drafter pattern.

If your Mac is asleep at fire time, launchd queues the job for next wake. Worst case the digest lands at 9:47am instead of 9:00am.

---

## Step 1: Test the runners manually

Before scheduling anything, confirm both runners work end-to-end from your terminal.

```bash
bash /Users/nickfletcher/Documents/ea-claude/projects/tool-radar-agent/launchd/run-pipeline.sh
```

Watch the log:

```bash
tail -f ~/Library/Logs/tool-radar-pipeline.log
```

You should see lines like `Sourced env from ...`, the pipeline's own log output (RSS items fetched, watchlist loaded, items enriched and inserted), and finally `===== run-pipeline finished =====`.

Then test the digest:

```bash
bash /Users/nickfletcher/Documents/ea-claude/projects/tool-radar-agent/launchd/run-digest.sh
tail -f ~/Library/Logs/tool-radar-digest.log
```

Slack should receive a digest. If both runners succeed, move on.

**Common failure: `Python not found at ...`** -- if you've upgraded pyenv, the Python path in the runner is stale. Find your current path with `which python3 && python3 -c "import sys; print(sys.executable)"`, then either edit the `PYTHON_BIN` line in both `run-pipeline.sh` and `run-digest.sh`, or set `PYTHON_BIN` as an env var before invoking the runner.

---

## Step 2: Install the launchd jobs

Copy both plist files into `~/Library/LaunchAgents/` and load them:

```bash
cp /Users/nickfletcher/Documents/ea-claude/projects/tool-radar-agent/launchd/com.studioresonate.tool-radar-pipeline.plist ~/Library/LaunchAgents/
cp /Users/nickfletcher/Documents/ea-claude/projects/tool-radar-agent/launchd/com.studioresonate.tool-radar-digest.plist ~/Library/LaunchAgents/

launchctl load -w ~/Library/LaunchAgents/com.studioresonate.tool-radar-pipeline.plist
launchctl load -w ~/Library/LaunchAgents/com.studioresonate.tool-radar-digest.plist
```

The `-w` flag persists the load across reboots.

Verify both are registered:

```bash
launchctl list | grep tool-radar
```

You should see both jobs listed. The first column shows PID (or `-` if not currently running), the second column shows last exit code (`0` if successful or never run).

---

## Step 3: Sanity-check with a manual fire

Trigger each job once while you're at the laptop, so you can confirm scheduled fires will work:

```bash
launchctl start com.studioresonate.tool-radar-pipeline
tail -f ~/Library/Logs/tool-radar-pipeline.log
```

Should run identically to Step 1's manual invocation.

```bash
launchctl start com.studioresonate.tool-radar-digest
tail -f ~/Library/Logs/tool-radar-digest.log
```

If both succeed, you're done. The pipeline fires tomorrow at 7am, the digest fires next Monday at 9am.

---

## Disable temporarily

If you ever need to pause the radar (e.g., on vacation, or while debugging):

```bash
launchctl unload -w ~/Library/LaunchAgents/com.studioresonate.tool-radar-pipeline.plist
launchctl unload -w ~/Library/LaunchAgents/com.studioresonate.tool-radar-digest.plist
```

To re-enable, run the `launchctl load -w ...` lines from Step 2 again.

---

## Operating notes

- **If your Mac is asleep at fire time**, launchd fires on next wake. The log will show actual fire time.
- **If you travel for the week and the laptop stays closed**, the daily pipeline misses days. When you wake the Mac, exactly one queued run fires (not one per missed day). Backfill is generally not needed; the next daily run picks up fresh content.
- **If you miss a Monday entirely**, run `launchctl start com.studioresonate.tool-radar-digest` Tuesday to send the digest a day late.
- **Editing the schedule** -- edit the plist in `~/Library/LaunchAgents/` (NOT the copy in the project directory; that one is just the source). Then unload and reload to pick up changes:
  ```bash
  launchctl unload -w ~/Library/LaunchAgents/com.studioresonate.tool-radar-pipeline.plist
  launchctl load -w ~/Library/LaunchAgents/com.studioresonate.tool-radar-pipeline.plist
  ```

---

## Files involved

| File | Role |
|---|---|
| `~/Library/LaunchAgents/com.studioresonate.tool-radar-pipeline.plist` | Daily pipeline schedule |
| `~/Library/LaunchAgents/com.studioresonate.tool-radar-digest.plist` | Weekly digest schedule |
| `~/Library/Logs/tool-radar-pipeline.log` | Pipeline run log (the one you'll actually read) |
| `~/Library/Logs/tool-radar-digest.log` | Digest run log |
| `projects/tool-radar-agent/launchd/run-pipeline.sh` | The pipeline runner |
| `projects/tool-radar-agent/launchd/run-digest.sh` | The digest runner |
| `projects/tool-radar-agent/.env` | All credentials sourced by both runners |
