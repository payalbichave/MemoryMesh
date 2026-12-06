@echo off
start "MemoryMesh backend" /D "%~dp0backend" cmd /k "..\.venv\Scripts\python -m alembic upgrade head && ..\.venv\Scripts\python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
start "MemoryMesh frontend" /D "%~dp0frontend" cmd /k "npm run dev"
