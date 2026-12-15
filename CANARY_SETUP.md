# Setting up the daily canary (Windows, one time, about 5 minutes)

1. Store your API key permanently for your user account (run once in PowerShell, then reopen PowerShell):
   `setx ANTHROPIC_API_KEY "paste-your-key-here"`
2. Write today's baseline folder name (for example `baseline_20261215T150000Z`) into a file named `baseline_folder.txt` in this folder.
3. Test the script once by hand:
   `powershell -ExecutionPolicy Bypass -File run_canary.ps1`
   Then check `canary_log.txt` and the new folder in `results`.
4. Schedule it: open Task Scheduler and choose Create Basic Task.
   - Name: Version risk canary
   - Trigger: Daily, starting Dec 16, 2026, at a fixed time (for example 9:00 AM)
   - Action: Start a program
     - Program: `powershell`
     - Arguments: `-ExecutionPolicy Bypass -File "C:\path\to\version-risk-test\run_canary.ps1"`
   - In the task's properties, tick "Run whether user is logged on or not" and "Run task as soon as possible after a scheduled start is missed".
5. On Dec 30, disable the task, then send the `summary.json` from every canary results folder.

The computer must be on (asleep is fine if "Wake the computer to run this task" is ticked under Conditions). A missed day is recorded as missed; do not run two in one day to catch up.
