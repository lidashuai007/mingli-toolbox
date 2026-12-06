@echo off
chcp 65001 >nul
cd /d "%~dp0"
start "BaZi Fortune Telling" cmd /k python -m streamlit run bazi_app.py --server.port 8503 --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
timeout /t 6 /nobreak >nul
start "" http://localhost:8503
exit
