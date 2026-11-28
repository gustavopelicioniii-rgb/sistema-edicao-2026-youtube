# Narração de TESTE com voz sintética do Windows (System.Speech). Não substitui a narração real.
# Uso: powershell -File ferramentas\tts_teste.ps1 -Texto roteiro_sem_diretivas.txt -Saida narracao.wav -Voz "Zira" -Velocidade 0
param([string]$Texto, [string]$Saida, [string]$Voz = "Zira", [int]$Velocidade = 0)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Name -like "*$Voz*" } | Select-Object -First 1
if (-not $v) { throw "voz '$Voz' não encontrada" }
$s.SelectVoice($v.VoiceInfo.Name)
$s.Rate = $Velocidade
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(48000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile((Resolve-Path -LiteralPath (Split-Path $Saida -Parent)).Path + "\" + (Split-Path $Saida -Leaf), $fmt)
$linhas = Get-Content -LiteralPath $Texto -Encoding UTF8 | Where-Object { $_ -and -not $_.StartsWith("@") -and -not $_.StartsWith("//") }
$s.Speak(($linhas -join " "))
$s.Dispose()
Write-Output "narração de teste gravada: $Saida"
