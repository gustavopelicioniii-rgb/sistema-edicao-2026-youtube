# Narracao PROVISORIA (voz OneCore do Windows, ex.: Daniel pt-BR) a partir do roteiro.txt.
# Serve para marcar o tempo do video; troque pela narracao definitiva (ex.: ElevenLabs) com o mesmo nome.
# Uso: powershell -ExecutionPolicy Bypass -File ferramentas\tts_provisorio.ps1 -Episodio episodios\meu-ep -Voz Daniel -Velocidade 1.1
# Linhas com @ (diretivas) e // (comentarios) sao ignoradas; cada paragrafo vira um trecho, com pausa entre eles.
param([string]$Episodio, [string]$Voz = 'Daniel', [double]$Velocidade = 1.1, [double]$Pausa = 0.45)
$ErrorActionPreference = 'Stop'
$ep = (Resolve-Path -LiteralPath $Episodio).Path
$tmp = Join-Path $ep 'trabalho\tts'
New-Item -ItemType Directory -Force $tmp | Out-Null
Get-ChildItem $tmp -Filter 'p*.wav' | Remove-Item -Force

Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, [type]$t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); [void]$task.Wait(-1); $task.Result }

$s = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$v = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.DisplayName -like "*$Voz*" } | Select-Object -First 1
if (-not $v) { throw "voz $Voz nao encontrada" }
$s.Voice = $v
$s.Options.SpeakingRate = $Velocidade

# paragrafos do roteiro (linha em branco separa)
$pars = @(); $atual = @()
foreach ($l in (Get-Content -LiteralPath (Join-Path $ep 'roteiro.txt') -Encoding UTF8)) {
  $t = $l.Trim()
  if ($t.StartsWith('@') -or $t.StartsWith('//')) { continue }
  if (-not $t) { if ($atual.Count) { $pars += ($atual -join ' '); $atual = @() }; continue }
  $atual += $t
}
if ($atual.Count) { $pars += ($atual -join ' ') }

$lista = @()
$i = 0
foreach ($p in $pars) {
  $i++
  $stream = Await ($s.SynthesizeTextToStreamAsync($p)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
  $size = [uint32]$stream.Size
  $reader = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
  [void](Await ($reader.LoadAsync($size)) ([uint32]))
  $bytes = New-Object byte[] $size
  $reader.ReadBytes($bytes)
  $f = Join-Path $tmp ('p{0:d3}.wav' -f $i)
  [IO.File]::WriteAllBytes($f, $bytes)
  $lista += $f
}
# junta com pausa entre paragrafos, 48 kHz
$entradas = @(); $filtro = ''
for ($k = 0; $k -lt $lista.Count; $k++) {
  $entradas += @('-i', $lista[$k])
  $filtro += "[$($k):a]aresample=48000,aformat=channel_layouts=mono,apad=pad_dur=$Pausa[a$k];"
}
$filtro += (0..($lista.Count - 1) | ForEach-Object { "[a$_]" }) -join ''
$filtro += "concat=n=$($lista.Count):v=0:a=1[s]"
$saida = Join-Path $ep 'narracao.wav'
& ffmpeg -y -v error @entradas -filter_complex $filtro -map '[s]' -ar 48000 -ac 1 -c:a pcm_s16le $saida
if ($LASTEXITCODE) { throw 'ffmpeg falhou' }
Write-Output "narracao PROVISORIA ($Voz, $($pars.Count) paragrafos): $saida"
