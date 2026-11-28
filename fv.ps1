# Atalho: .\fv.ps1 <comando> [opções]   (usa o Python do .venv local)
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
& "$PSScriptRoot\.venv\Scripts\python.exe" "$PSScriptRoot\fv.py" @args
exit $LASTEXITCODE
