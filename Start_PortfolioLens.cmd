@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1

if not exist "pyproject.toml" (
  echo Extract the ZIP first and open this file from the extracted folder.
  goto :fail
)

set "PC_ARCH=%PROCESSOR_ARCHITECTURE%"
if defined PROCESSOR_ARCHITEW6432 set "PC_ARCH=%PROCESSOR_ARCHITEW6432%"
if /i not "%PC_ARCH%"=="AMD64" (
  echo This launcher is for x64 Windows. See the README for manual setup.
  goto :fail
)

if not exist ".runtime\uv.exe" call :get_uv
if errorlevel 1 goto :fail

echo Starting PortfolioLens at 127.0.0.1:8000.
echo The first launch can take a few minutes to install Python, packages, and model weights.
echo Keep this window open while using the brief.

".runtime\uv.exe" run --locked --python 3.12 --extra experiment python -m scripts.app --open-browser
if errorlevel 1 goto :fail
popd
exit /b 0

:fail
echo PortfolioLens could not start. Review the message above or see the README.
pause
popd
exit /b 1

:get_uv
echo Downloading the pinned Astral uv executable from PyPI...
powershell.exe -NoLogo -NoProfile -NonInteractive -Command ^
  "$ErrorActionPreference='Stop';" ^
  "$temp=Join-Path ([IO.Path]::GetTempPath()) ('portfoliolens-'+[guid]::NewGuid());" ^
  "try { New-Item -ItemType Directory -Path $temp | Out-Null;" ^
  "$zip=Join-Path $temp 'uv.zip';" ^
  "Invoke-WebRequest -UseBasicParsing -Uri 'https://files.pythonhosted.org/packages/59/e9/646732e4df8bf1bae092fc6ec6ba7342e761765e21be7abc9407d55d7212/uv-0.13.13-py3-none-win_amd64.whl' -OutFile $zip;" ^
  "if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne '1ea07f3b99c765389a9373b132d221da89fe592571a10c561a7f0571c5a2292f') { throw 'uv download checksum mismatch' };" ^
  "$expanded=Join-Path $temp 'unpacked'; Expand-Archive -LiteralPath $zip -DestinationPath $expanded;" ^
  "New-Item -ItemType Directory -Path '.runtime' -Force | Out-Null;" ^
  "Copy-Item -LiteralPath (Join-Path $expanded 'uv-0.13.13.data\scripts\uv.exe') -Destination '.runtime\uv.exe' -Force" ^
  "} finally { if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Recurse -Force } }"
exit /b %errorlevel%
