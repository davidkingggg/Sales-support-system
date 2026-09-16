@echo off
chcp 65001 >nul
echo =======================================================
echo   合盛硅业 · M7 智能研报子系统
echo   自动采集 ➔ 指标运算 ➔ V5.1 HTML ➔ 多维表格 ➔ 钉钉推送
echo =======================================================
echo.

cd /d "%~dp0"
python main.py --run-now

if %errorlevel% equ 0 (
    echo.
    echo [OK] 每日 AI 研报全链路执行成功！
    echo 最新报告: %~dp0reports\daily_report_latest.html
) else (
    echo.
    echo [ERROR] 生成异常，请查看日志。
)

echo.
pause
