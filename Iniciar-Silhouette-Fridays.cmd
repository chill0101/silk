@echo off
setlocal
cd /d "%~dp0"
if not defined DESIGN_PY_PORT set "DESIGN_PY_PORT=8010"
docker compose up --build -d --wait --wait-timeout 90
if errorlevel 1 goto failure
for %%P in (%DESIGN_PY_PORT% 8001) do (
  curl.exe -fsS --retry 20 --retry-delay 1 --retry-all-errors --max-time 5 -o NUL "http://127.0.0.1:%%P/studio/app.js"
  if errorlevel 1 goto failure
  curl.exe -fsS -H "Content-Type: application/json" -d "{}" "http://127.0.0.1:%%P/v1/metrics"
  if errorlevel 1 goto failure
)
echo.
echo Silhouette Fridays Python http://127.0.0.1:%DESIGN_PY_PORT%/
echo Silhouette Fridays Rust   http://127.0.0.1:8001/
if /i not "%~1"=="--sin-ventana" start "" "http://127.0.0.1:%DESIGN_PY_PORT%/"
exit /b 0
:failure
echo Revisa Docker Desktop y los puertos %DESIGN_PY_PORT% y 8001.
if /i not "%~1"=="--sin-ventana" pause
exit /b 1
