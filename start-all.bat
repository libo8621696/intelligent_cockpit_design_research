@echo off
chcp 65001 > nul
title 民用飞机智能驾驶舱交互设计工具平台 - 一键启动
setlocal enabledelayedexpansion

echo.
echo ==========================================
echo  民用飞机智能驾驶舱交互设计工具平台
echo  一键启动脚本
echo ==========================================
echo.

REM === Check prerequisites ===
echo [环境检查] 正在验证开发环境...

where java >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 Java，请安装 JDK 8 或更高版本。
    echo        下载地址：https://adoptium.net/
    pause
    exit /b 1
)
for /f "tokens=*" %%i in ('java -version 2^>^&1 ^| findstr /i "version"') do echo          Java: %%i

where node >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 Node.js，请安装 Node.js 18 或更高版本。
    echo        下载地址：https://nodejs.org/
    pause
    exit /b 1
)
for /f "tokens=*" %%i in ('node --version 2^>^&1') do echo          Node.js: %%i
echo          npm:
npm --version 2>&1
echo [环境检查] 环境就绪。
echo.

REM === Build and start backend ===
echo ==========================================
echo  [1/2] 编译并启动后端服务 ^(端口 8080^)
echo ==========================================
echo.

cd /d "%~dp0backend"

echo 正在编译后端项目（首次编译可能需要下载依赖，请耐心等待）...
call mvnw.cmd clean package -DskipTests -q
if errorlevel 1 (
    echo.
    echo ==========================================
    echo  后端编译失败！
    echo  请尝试手动运行 start-backend.bat 查看详细错误。
    echo ==========================================
    cd /d "%~dp0"
    pause
    exit /b 1
)
echo 后端编译成功。

echo 正在启动后端服务...
start "Backend - Cockpit (Port 8080)" cmd /k "cd /d \"%~dp0backend\" && java -jar target\cockpit-backend-1.0.0.jar && echo. && echo 后端已停止。 && pause"
cd /d "%~dp0"

echo 正在等待后端就绪...
set /a RETRY=0
:WAIT_BACKEND
timeout /t 3 /nobreak > nul
set /a RETRY+=1
powershell -Command "try { $r = Invoke-WebRequest -Uri 'http://localhost:8080/api/dashboard' -TimeoutSec 3 -UseBasicParsing; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>nul
if errorlevel 1 (
    if !RETRY! lss 20 (
        echo 等待中... ^(!RETRY!/20^)
        goto WAIT_BACKEND
    ) else (
        echo [警告] 后端在 60 秒内未就绪，将继续启动前端。
        echo         请检查 "Backend - Cockpit (Port 8080)" 窗口中的日志。
    )
) else (
    echo 后端服务已就绪 ^(耗时约 !RETRY!x3 秒^)
)
echo.

REM === Install deps and start frontend ===
echo ==========================================
echo  [2/2] 安装依赖并启动前端 ^(端口 5173^)
echo ==========================================
echo.

cd /d "%~dp0frontend"

echo 正在安装前端依赖...
call npm install
if errorlevel 1 (
    echo.
    echo ==========================================
    echo  前端依赖安装失败！
    echo  请尝试手动运行 start-frontend.bat 查看详细错误。
    echo ==========================================
    cd /d "%~dp0"
    pause
    exit /b 1
)
echo 依赖安装完成。

echo 正在启动前端开发服务器...
start "Frontend - Cockpit (Port 5173)" cmd /k "cd /d \"%~dp0frontend\" && npm run dev && echo. && echo 前端已停止。 && pause"
cd /d "%~dp0"

echo 正在等待前端就绪...
set /a RETRY=0
:WAIT_FRONTEND
timeout /t 2 /nobreak > nul
set /a RETRY+=1
powershell -Command "try { $r = Invoke-WebRequest -Uri 'http://localhost:5173' -TimeoutSec 3 -UseBasicParsing; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>nul
if errorlevel 1 (
    if !RETRY! lss 15 (
        goto WAIT_FRONTEND
    )
)

echo.
echo ==========================================
echo  启动完成！
echo.
echo  前端地址：    http://<DEPLOY_HOST>:5173
echo  后端地址：    http://<DEPLOY_HOST>:8080
echo ==========================================
echo.

echo 正在打开浏览器...
start http://<DEPLOY_HOST>:5173

echo 按任意键关闭此窗口（不会影响前后端运行）...
pause > nul
