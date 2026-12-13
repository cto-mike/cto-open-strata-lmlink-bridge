@echo off
echo [%date% %time%] argv: %* >> "%~dp0spike-invocations.log"
"C:\Users\mikeomni\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0\python.exe" "%~dp0spike_engine.py" %*