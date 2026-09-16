@echo off
chcp 65001 >nul
title 销售支持中台 · Web API 网关与驾驶舱
echo ======================================================================
echo   🚀 正在启动 销售业务支持中台 · 本地 Web 驾驶舱与 API 网关...
echo   访问地址: http://127.0.0.1:8899/dashboard.html
echo ======================================================================
echo.

python web_server.py --port 8899

pause
