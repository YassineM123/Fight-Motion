@echo off
rem Fight Motion command line - uses the project's own Python environment.
"%~dp0.venv\Scripts\python.exe" "%~dp0fm.py" %*
