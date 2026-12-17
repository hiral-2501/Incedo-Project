Set WshShell = CreateObject("WScript.Shell")
projDir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = projDir
WshShell.Run "cmd /c ""backend\.venv\Scripts\python.exe"" -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 > data\backend.log 2>&1", 0, False
WshShell.Run "cmd /c cd /d """ & projDir & "\frontend"" && npm run dev -- --host --port 5173 > ..\data\frontend.log 2>&1", 0, False
