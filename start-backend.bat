@echo off
chcp 65001 > nul
title Backend - Cockpit (Port 8080)
cd /d "%~dp0backend"
echo ==========================================
echo  启动后端服务（端口 8080）
echo ==========================================
echo.
echo [1/2] 正在编译后端项目...
call mvnw.cmd clean package -DskipTests -q
if errorlevel 1 (
    echo.
    echo ==========================================
    echo  后端编译失败！请检查上方错误信息。
    echo  常见原因：
    echo  - JDK 未安装或版本不正确（需要 JDK 8+）
    echo  - Maven 依赖下载失败（检查网络连接）
    echo ==========================================
    echo.
    pause
    exit /b 1
)
echo [1/2] 编译成功 ^(target\cockpit-backend-1.0.0.jar^)
echo.
echo [2/2] 正在启动 Spring Boot 应用...
echo.
start "Backend - Cockpit (Port 8080)" cmd /k "cd /d \"%~dp0backend\" && java -jar target\cockpit-backend-1.0.0.jar && echo. && echo 后端已停止。 && pause"
echo 后端服务已在新窗口启动，请查看 "Backend - Cockpit (Port 8080)" 窗口。
echo 后端地址：http://<DEPLOY_HOST>:8080
echo.
