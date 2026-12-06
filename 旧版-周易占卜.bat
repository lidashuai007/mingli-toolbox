@echo off
chcp 65001 >nul
cd /d "%~dp0"
start "IChing Offline Server" cmd /k python -m streamlit run app_full_offline.py --server.port 8502 --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
timeout /t 6 /nobreak >nul
start "" http://localhost:8502
exit
