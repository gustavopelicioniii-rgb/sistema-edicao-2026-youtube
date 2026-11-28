#requires -Version 5.1
<#
.SYNOPSIS
Identifica o processo que escuta a porta 8765 e distingue o painel antigo.
.DESCRIPTION
O modo padrao e de consulta. -Json fornece o diagnostico sem interacao.
Com -Encerrar, apenas um painel validado como antigo pode ser encerrado.
Sao exigidos o PID digitado e a confirmacao do PowerShell.
#>
[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'High')]
param(
    [ValidateRange(1, 65535)][int]$Porta = 8765,
    [switch]$Json,
    [switch]$Encerrar
)

function Testar-MesmoCaminho {
    param([string]$A, [string]$B)
    if (-not $A -or -not $B) { return $false }
    try {
        $aa = [IO.Path]::GetFullPath($A).TrimEnd('\', '/')
        $bb = [IO.Path]::GetFullPath($B).TrimEnd('\', '/')
        return [string]::Equals($aa, $bb, [StringComparison]::OrdinalIgnoreCase)
    } catch { return $false }
}

function Obter-ArgumentoPainel {
    param($Processo)
    if (-not $Processo.CommandLine -or $Processo.Name -notmatch '^python(?:w|[0-9.]*)?\.exe$') { return }
    $argsProcesso = @([regex]::Matches($Processo.CommandLine, '"([^"]*)"|([^\s"]+)') | ForEach-Object {
        if ($_.Groups[1].Success) { $_.Groups[1].Value } else { $_.Groups[2].Value }
    })
    $i = 1
    while ($i -lt $argsProcesso.Count -and $argsProcesso[$i] -cmatch '^-[BEsIuOPq]+$') { $i++ }
    if ($i + 1 -ge $argsProcesso.Count -or $argsProcesso[$i + 1] -cne 'painel') { return }
    if ([IO.Path]::GetFileName($argsProcesso[$i]) -ieq 'fv.py') {
        return [pscustomobject]@{ script = $argsProcesso[$i]; interpretador = $argsProcesso[0] }
    }
}

function Obter-IdentidadePainel {
    param($Processo, [string]$Atual, [string]$Antigo, $ProcessoPai = $null)
    $exe = $Processo.ExecutablePath
    $saida = [ordered]@{ estado = 'desconhecido'; caminho = $null; executavel = $exe; evidencia = $null }
    $invocacao = Obter-ArgumentoPainel $Processo
    if (-not $invocacao) { return [pscustomobject]$saida }
    $script = $invocacao.script
    if ($script -match '^[A-Za-z]:[\\/]') {
        try { $saida.caminho = [IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($script)) }
        catch { return [pscustomobject]$saida }
        $saida.evidencia = 'fv.py com caminho absoluto'
        if (Testar-MesmoCaminho $saida.caminho $Atual) { $saida.estado = 'atual' }
        elseif (Testar-MesmoCaminho $saida.caminho $Antigo) { $saida.estado = 'antigo' }
        else { $saida.estado = 'outro_painel' }
        return [pscustomobject]$saida
    }

    $interpretadores = @($exe, $invocacao.interpretador)
    if ($ProcessoPai.CreationDate -and $Processo.CreationDate -and
            $ProcessoPai.CreationDate -le $Processo.CreationDate) {
        $pai = Obter-ArgumentoPainel $ProcessoPai
        if ($pai -and $pai.script -eq $script) {
            $interpretadores += @($ProcessoPai.ExecutablePath, $pai.interpretador)
        }
    }
    foreach ($candidato in @(@{ caminho = $Atual; estado = 'possivel_atual' },
                              @{ caminho = $Antigo; estado = 'possivel_antigo' })) {
        foreach ($interpretador in $interpretadores) {
            if ($interpretador -and $interpretador -match '^[A-Za-z]:[\\/]' -and (
                    (Testar-MesmoCaminho $interpretador (Join-Path $candidato.caminho '.venv\Scripts\python.exe')) -or
                    (Testar-MesmoCaminho $interpretador (Join-Path $candidato.caminho '.venv\Scripts\pythonw.exe')))) {
                $saida.estado = $candidato.estado
                $saida.caminho = $candidato.caminho
                $saida.evidencia = 'Interpretador da venv; a pasta de trabalho nao pode ser confirmada'
                return [pscustomobject]$saida
            }
        }
    }
    return [pscustomobject]$saida
}

function Consultar-PortaPainel {
    param([int]$Numero, [string]$Atual, [string]$Antigo)
    $ouvintes = @(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object LocalPort -eq $Numero)
    foreach ($grupo in ($ouvintes | Group-Object -Property OwningProcess)) {
        $idProcesso = [int]$grupo.Name
        $processo = Get-CimInstance -ClassName Win32_Process -Filter "ProcessId = $idProcesso" -ErrorAction SilentlyContinue
        $processoPai = $null
        if ($processo.ParentProcessId -gt 0) {
            $idPai = [int]$processo.ParentProcessId
            $processoPai = Get-CimInstance -ClassName Win32_Process -Filter "ProcessId = $idPai" -ErrorAction SilentlyContinue
        }
        $origem = Obter-IdentidadePainel $processo $Atual $Antigo $processoPai
        [pscustomobject][ordered]@{
            pid = $idProcesso
            enderecos = @($grupo.Group | Select-Object -ExpandProperty LocalAddress -Unique)
            estado = $origem.estado
            caminho = $origem.caminho
            executavel = $origem.executavel
            evidencia = $origem.evidencia
            iniciado_em = if ($processo.CreationDate) { $processo.CreationDate.ToUniversalTime().ToString('o') } else { $null }
        }
    }
}

if ($MyInvocation.InvocationName -eq '.') { return }

$ErrorActionPreference = 'Stop'
if ($Json -and $Encerrar) { throw 'Use -Json para consulta ou -Encerrar para confirmar interativamente.' }
$raizAtual = Split-Path -Parent $PSScriptRoot
$videos = [Environment]::GetFolderPath([Environment+SpecialFolder]::MyVideos)
if (-not $videos) { $videos = Join-Path $env:USERPROFILE 'Videos' }
$raizAntiga = Join-Path $videos 'VIDEOS CLAUDE CODE\fluxo-video'
$processos = @(Consultar-PortaPainel -Numero $Porta -Atual $raizAtual -Antigo $raizAntiga)

if ($Json) {
    [pscustomobject]@{ porta = $Porta; processos = $processos } | ConvertTo-Json -Depth 5 -Compress
    return
}

if (-not $processos.Count) {
    Write-Host "Porta $Porta livre."
    return
}

$processos | Format-Table pid, enderecos, estado, caminho, executavel, evidencia -Wrap -AutoSize | Out-Host
if (-not $Encerrar) { return }

$antigos = @($processos | Where-Object { $_.estado -eq 'antigo' -and $_.iniciado_em })
if ($antigos.Count -ne 1) {
    Write-Host 'A porta precisa ter exatamente um painel antigo confirmado para o encerramento por este script.'
    return
}

$alvo = $antigos[0]
if (-not $PSCmdlet.ShouldProcess("PID $($alvo.pid) em $($alvo.caminho)", 'Encerrar o painel antigo')) { return }
if ((Read-Host "Digite o PID $($alvo.pid) para confirmar") -ne [string]$alvo.pid) {
    Write-Host 'Encerramento cancelado.'
    return
}

$processo = Get-Process -Id $alvo.pid -ErrorAction Stop
try {
    # Abrir o handle antes da nova leitura protege contra reutilizacao do PID.
    $null = $processo.Handle
    $confirmado = @(Consultar-PortaPainel -Numero $Porta -Atual $raizAtual -Antigo $raizAntiga |
        Where-Object { $_.pid -eq $alvo.pid -and $_.estado -eq 'antigo' -and $_.iniciado_em -eq $alvo.iniciado_em })
    if ($processo.HasExited -or $confirmado.Count -ne 1) {
        Write-Host 'O processo da porta mudou. Encerramento cancelado.'
        return
    }
    $processo.Kill()
    Write-Host "Encerramento solicitado ao PID $($alvo.pid)."
} finally {
    $processo.Dispose()
}
