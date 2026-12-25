@echo off
chcp 65001 >nul
cd /d "%~dp0"
python stock_bot.py >> stock_bot.log 2>&1
