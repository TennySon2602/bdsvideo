@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ===============================================================
echo   BANG DIEU KHIEN DANG HOI NHOM BDS - LYNN TIMES NAM HA NOI
echo   Dang mo trinh duyet tai http://127.0.0.1:8765 ...
echo   (Giu cua so nay mo trong luc su dung; dong cua so de tat)
echo ===============================================================
".venv\Scripts\python.exe" group_content_kit.py --mode serve --port 8765
pause
