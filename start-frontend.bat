@echo off
chcp 65001 > nul
title Frontend - Cockpit (Port 5173)
cd /d "%~dp0frontend"
echo ==========================================
echo  启动前端服务（端口 5173）
echo ==========================================
echo.
echo [1/2] 正在安装前端依赖...
call npm install
if errorlevel 1 (
    echo.
    echo ==========================================
    echo  前端依赖安装失败！请检查上方错误信息。
    echo  常见原因：
    echo  - Node.js 未安装或版本不正确（需要 Node.js 18+）
    echo  - npm 注册表连接失败（检查网络/代理设置）
    echo ==========================================
    echo.
    pause
    exit /b 1
)
echo [1/2] 依赖安装完成。
echo.
echo [2/2] 正在启动 Vite 开发服务器...
echo.
start "Frontend - Cockpit (Port 5173)" cmd /k "cd /d \"%~dp0frontend\" && npm run dev && echo. && echo 前端已停止。 && pause"
echo 前端服务已在新窗口启动，请查看 "Frontend - Cockpit (Port 5173)" 窗口。
echo 前端地址：http://<DEPLOY_HOST>:5173
echo.
