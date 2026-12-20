@echo off
REM Removes the 3 PFE Hunter scheduled tasks (your files and database stay).
powershell -NoProfile -Command "Get-ScheduledTask -TaskName 'PFE Hunter*' | Unregister-ScheduledTask -Confirm:$false; 'PFE Hunter tasks removed.'"
pause
