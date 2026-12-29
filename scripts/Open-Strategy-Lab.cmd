@echo off
setlocal
cd /d "%~dp0.."
echo Paper Strategy Lab - no real orders or account keys.
echo After the server starts, open http://127.0.0.1:8767/lab/ in your browser.
where py >nul 2>nul
if errorlevel 1 goto use_python
py -3 -m tradebot.strategy_lab %*
goto done
:use_python
python -m tradebot.strategy_lab %*
:done
if errorlevel 1 pause
