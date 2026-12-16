@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "ERRORLEVEL="
pushd "%~dp0"
if not "%ERRORLEVEL%"=="0" (
  echo Could not open the extracted project folder. Move it to a writable folder and try again.
  pause
  exit /b 1
)

if not exist "pyproject.toml" goto :incomplete
if not exist "uv.lock" goto :incomplete

set "PC_ARCH=%PROCESSOR_ARCHITECTURE%"
if defined PROCESSOR_ARCHITEW6432 set "PC_ARCH=%PROCESSOR_ARCHITEW6432%"
if /i not "%PC_ARCH%"=="AMD64" goto :architecture

set "PL_MODE_FLAG=--rules-only"
if not "%~2"=="" goto :usage
if "%~1"=="" goto :bootstrap
if /i "%~1"=="--rules-only" goto :bootstrap
if /i not "%~1"=="--with-bge" goto :usage
set "PL_MODE_FLAG=--with-bge"

:bootstrap
if exist ".runtime\uv.exe" goto :setup
call :get_uv
if not "%ERRORLEVEL%"=="0" goto :uv_failed
if not exist ".runtime\uv.exe" goto :uv_failed

:setup
if not "%PL_MODE_FLAG%"=="--with-bge" goto :sync_base
echo Preparing optional model packages. The first setup can take a few minutes.
".runtime\uv.exe" sync --locked --inexact --python 3.12 --extra experiment
if "%ERRORLEVEL%"=="0" goto :launch
echo.
echo Model packages could not be installed. Trying the smaller rules-only setup.

:sync_base
set "PL_MODE_FLAG=--rules-only"
".runtime\uv.exe" sync --locked --inexact --python 3.12
if not "%ERRORLEVEL%"=="0" goto :deps_failed
echo Starting in rules mode. To try the Chinese BGE model, use Start_PortfolioLens.cmd --with-bge.

:launch
echo Starting PortfolioLens at http://127.0.0.1:8000/.
echo Keep this window open while using the brief. Press Ctrl+C to stop.
".runtime\uv.exe" run --no-sync --python 3.12 python -m scripts.app --open-browser %PL_MODE_FLAG%
if not "%ERRORLEVEL%"=="0" goto :app_failed
popd
exit /b 0

:incomplete
echo Extract the entire ZIP first. This launcher needs pyproject.toml and uv.lock in the same folder.
goto :fail

:architecture
echo This launcher is for x64 Windows. See the README for manual setup.
goto :fail

:usage
echo Usage: Start_PortfolioLens.cmd [--rules-only or --with-bge]
goto :fail

:uv_failed
echo Could not install pinned uv. Check access to files.pythonhosted.org and write permission to this folder.
echo If the checksum check failed, try again from a fresh project ZIP. Do not bypass the check.
goto :fail

:deps_failed
echo The base Python environment could not be prepared. See the uv error above.
echo Check internet access to Python and PyPI downloads, free disk space, and folder write permissions.
goto :fail

:app_failed
echo PortfolioLens stopped with a server error. See the message above.
echo If port 8000 is in use, close the other instance or see docs\windows.md to use another port.

:fail
pause
popd
exit /b 1

:get_uv
echo Downloading the pinned Astral uv executable from PyPI...
powershell.exe -NoLogo -NoProfile -NonInteractive -Command ^
  "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue';" ^
  "$temp=Join-Path ([IO.Path]::GetTempPath()) ('portfoliolens-'+[guid]::NewGuid());" ^
  "try { New-Item -ItemType Directory -Path $temp | Out-Null;" ^
  "$zip=Join-Path $temp 'uv.zip';" ^
  "Invoke-WebRequest -UseBasicParsing -Uri 'https://files.pythonhosted.org/packages/59/e9/646732e4df8bf1bae092fc6ec6ba7342e761765e21be7abc9407d55d7212/uv-0.13.13-py3-none-win_amd64.whl' -OutFile $zip;" ^
  "$sha=[Security.Cryptography.SHA256]::Create(); $stream=[IO.File]::OpenRead($zip);" ^
  "try { $digest=[BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','') } finally { $stream.Dispose(); $sha.Dispose() };" ^
  "if ($digest -ne '1ea07f3b99c765389a9373b132d221da89fe592571a10c561a7f0571c5a2292f') { throw 'uv download checksum mismatch' };" ^
  "[void][Reflection.Assembly]::Load('System.IO.Compression.FileSystem, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089');" ^
  "$expanded=Join-Path $temp 'unpacked'; [IO.Compression.ZipFile]::ExtractToDirectory($zip,$expanded);" ^
  "New-Item -ItemType Directory -Path '.runtime' -Force | Out-Null;" ^
  "Copy-Item -LiteralPath (Join-Path $expanded 'uv-0.13.13.data\scripts\uv.exe') -Destination '.runtime\uv.exe' -Force" ^
  "} finally { if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Recurse -Force } }"
exit /b %errorlevel%
