@echo off
REM PFE Hunter - Windows install: Python packages, profile, scheduled tasks (agents every 6 h, inbox every hour, dashboard at logon)
cd /d "%~dp0"
where python >nul 2>nul || (echo Python is missing: install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH". & pause & exit /b 1)
python -m pip install -r requirements.txt || (echo pip install failed & pause & exit /b 1)
if not exist profile.json (
  copy profile.example.json profile.json >nul
  echo profile.json created: open it and replace the example data with YOUR data, then run this file again.
  notepad profile.json
  pause
  exit /b 0
)
python agents.py selftest || (echo Self-test failed: check profile.json & pause & exit /b 1)
for /f "delims=" %%P in ('where pythonw') do (set PYW=%%P& goto :found)
:found
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d='%~dp0'.TrimEnd('\'); $py='%PYW%';" ^
  "$s=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew;" ^
  "function T($n,$arg,$trig,$lim){ $st=$s.Clone(); $st.ExecutionTimeLimit=$lim; Register-ScheduledTask -TaskName $n -Action (New-ScheduledTaskAction -Execute $py -Argument $arg -WorkingDirectory $d) -Trigger $trig -Settings $st -Force | Out-Null }" ^
  "T 'PFE Hunter - agents' ('\"'+$d+'\agents.py\" all') (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(10) -RepetitionInterval (New-TimeSpan -Hours 6)) 'PT3H';" ^
  "T 'PFE Hunter - inbox' ('\"'+$d+'\agents.py\" inbox') (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(30) -RepetitionInterval (New-TimeSpan -Hours 1)) 'PT30M';" ^
  "T 'PFE Hunter - dashboard' ('\"'+$d+'\server.py\"') (New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME) 'PT0S';" ^
  "Get-ScheduledTask -TaskName 'PFE Hunter*' | Select TaskName,State | Format-Table -AutoSize"
echo.
echo Install complete. Opening the dashboard: in "Reglages", add your Gmail app password.
call start_dashboard.cmd
pause
