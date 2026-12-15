# Daily canary run for the version-risk study.
# Pre-registered window: Dec 16-29, 2026 (14 days). Detection rule: RED on any day, or YELLOW on two consecutive days.
# Usage: powershell -ExecutionPolicy Bypass -File run_canary.ps1
# Requires: the ANTHROPIC_API_KEY user environment variable, and today's baseline folder name in baseline_folder.txt
Set-Location -Path $PSScriptRoot
$baseline = (Get-Content baseline_folder.txt).Trim()
$repeats = 3            # set to 1 for a cheaper run (30 calls a day); fix this before Dec 16 and do not change it
$stamp = Get-Date -Format "yyyy-MM-dd"
"[$stamp] canary start" | Out-File -Append canary_log.txt
python vrtest.py run --config config\canary.json --repeats $repeats 2>&1 | Out-File -Append canary_log.txt
$latest = (Get-ChildItem runs -Directory -Filter canary_* | Sort-Object Name | Select-Object -Last 1).FullName
python vrtest.py analyze --baseline "runs\$baseline" --changed "$latest" --key studies\answer_keys\screening_key.json 2>&1 | Out-File -Append canary_log.txt
git add runs results canary_log.txt
git commit -m "Canary $stamp"
git push
"[$stamp] canary done" | Out-File -Append canary_log.txt
