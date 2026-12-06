@echo off
setlocal
cd /d "%~dp0"
echo Uploading MemoryMesh to https://github.com/payalbichave/MemoryMesh
echo.
where git >nul 2>nul
if errorlevel 1 (
  echo Git is not installed. Install it from https://git-scm.com/download/win and run this again.
  pause
  exit /b 1
)
if not exist ".git" git init -b main
git config user.email >nul 2>nul || git config user.email "payalbichave@users.noreply.github.com"
git config user.name >nul 2>nul || git config user.name "payalbichave"
git add -A
git commit -m "MemoryMesh: conflict-aware long-term AI memory with Vercel deployment" >nul 2>nul
git branch -M main
git remote remove origin >nul 2>nul
git remote add origin https://github.com/payalbichave/MemoryMesh.git
echo Pushing... if a GitHub sign-in window opens, sign in as payalbichave.
git push -u origin main
if errorlevel 1 (
  echo.
  echo Push failed. See the message above.
) else (
  echo.
  echo Done. The code is on GitHub.
)
pause
