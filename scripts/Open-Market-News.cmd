@echo off
setlocal
cd /d "%~dp0.."
echo Market context - read-only, no account keys or orders.
echo After server starts, open http://127.0.0.1:8769/news/ in your browser.
where py >nul 2>nul
if errorlevel 1 goto use_python
py -3 -m tradebot.market_news_ui %*
goto done
:use_python
python -m tradebot.market_news_ui %*
:done
if errorlevel 1 pause
