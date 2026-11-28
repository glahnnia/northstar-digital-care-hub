@echo off
setlocal
cd /d "%~dp0"
if not exist "app.py" (
 echo ERROR: app.py is missing in the project folder.
 pause
 exit /b 1
)
set "PY=%USERPROFILE%\carehub-venv\Scripts\python.exe"
if not exist "%PY%" (
 echo ERROR: Existing carehub-venv environment not found.
 echo See README.md for Python virtual environment instructions.
 pause
 exit /b 1
)
"%PY%" -m streamlit run app.py
if errorlevel 1 pause
