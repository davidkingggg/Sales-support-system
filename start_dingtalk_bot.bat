@echo off
chcp 65001 >nul
title 销售支持中台 · 钉钉企业机器人双向监听服务 (Stream 模式)
echo ======================================================================
echo   🤖 正在启动 销售业务支持中台 · 钉钉企业机器人双向通信服务 (Stream 模式)...
echo   技术特点: WSS 官方长连接 (免公网 IP / 免域名证书 / 零内网穿透)
echo ======================================================================
echo.

python ports/dingtalk_stream_service.py

if errorlevel 1 (
    echo.
    echo [错误] 启动异常，请检查 .env 配置或运行: pip install dingtalk-stream
    pause
)
