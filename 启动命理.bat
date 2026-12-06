@echo off
chcp 65001 >nul
cd /d "%~dp0"
start "MingLi Toolbox" cmd /k python -m streamlit run main.py --server.port 8505 --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
timeout /t 6 /nobreak >nul
start "" http://localhost:8505
exit
