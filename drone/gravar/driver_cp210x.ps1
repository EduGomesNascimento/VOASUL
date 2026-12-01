# Instala o driver USB do CP2102 / CP210x (Silicon Labs), o chip USB do ESP32 DevKit.
# Usado pelo GRAVAR.bat (opcao 6, ou sozinho quando ele acha um CP2102 sem driver).
#
#   -SoVerificar : nao instala nada; sai com 1 se houver um CP210x sem driver, 0 se nao.
#   -Filho       : uso interno (a copia que roda como administrador).
#
# Baixa o "CP210x Universal Windows Driver" do site oficial da Silicon Labs e instala com o
# pnputil do proprio Windows. Se o download falhar, usa um zip que voce tenha baixado
# (pasta Downloads ou ao lado deste arquivo) ou abre a pagina para baixar.
param([switch]$SoVerificar, [switch]$Filho)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'   # a barra de progresso deixa o download 10x mais lento
$url    = 'https://www.silabs.com/documents/public/software/CP210x_Universal_Windows_Driver.zip'
$pagina = 'https://www.silabs.com/developer-tools/usb-to-uart-bridge-vcp-drivers'

function SemDriver {
  Get-CimInstance Win32_PnPEntity | Where-Object {
    ($_.PNPDeviceID -match 'VID_10C4&PID_EA6' -or $_.Name -match 'CP210') -and $_.ConfigManagerErrorCode -ne 0
  }
}
function PortasCP { Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match 'CP210.*\(COM\d+\)' } }
function Fim($codigo) {
  if ($Filho) { Write-Host ''; Read-Host 'Aperte ENTER para fechar esta janela' | Out-Null }
  exit $codigo
}

if ($SoVerificar) { if (SemDriver) { exit 1 } else { exit 0 } }

# ---- precisa de administrador para instalar driver
$eu = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $eu.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Host ' O Windows vai pedir permissao de administrador para instalar o driver: clique em Sim.'
  try {
    $p = Start-Process powershell -Verb RunAs -Wait -PassThru -ErrorAction Stop -ArgumentList @(
      '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-Filho')
    $codigo = $p.ExitCode
  } catch {
    Write-Host ' Permissao negada: o driver nao foi instalado.'
    exit 5
  }
  $portas = PortasCP
  if ($portas) {
    Write-Host ''
    Write-Host ' PRONTO. Placa reconhecida:'
    $portas | ForEach-Object { Write-Host ('    ' + $_.Name) }
  }
  exit $codigo
}

# ---- daqui para baixo, como administrador
Write-Host ''
Write-Host ' === Driver USB do CP2102 / CP210x (Silicon Labs) ==='
$tmp = Join-Path $env:TEMP 'voasul_cp210x'
$zip = Join-Path $env:TEMP 'voasul_cp210x.zip'
Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue

$ok = $false
try {
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  Write-Host ' Baixando o driver oficial da Silicon Labs (cerca de 1 MB)...'
  Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing -ErrorAction Stop
  $ok = (Test-Path $zip) -and ((Get-Item $zip).Length -gt 100000)
} catch {
  Write-Host ' O download automatico nao funcionou.'
}

if (-not $ok) {
  $pastas = @($PSScriptRoot, (Join-Path $env:USERPROFILE 'Downloads'))
  $achados = @(Get-ChildItem -Path $pastas -Filter 'CP210x*.zip' -ErrorAction SilentlyContinue |
               Sort-Object LastWriteTime -Descending)
  if ($achados.Count -gt 0) {
    $zip = $achados[0].FullName
    $ok = $true
    Write-Host " Usando o zip ja baixado: $zip"
  }
}

if (-not $ok) {
  Write-Host ''
  Write-Host ' Vou abrir a pagina da Silicon Labs no navegador. Nela:'
  Write-Host '   1. aba Downloads -> "CP210x Universal Windows Driver" (zip);'
  Write-Host '   2. deixe o zip na pasta Downloads, sem extrair;'
  Write-Host '   3. rode a opcao 6 do GRAVAR.bat de novo.'
  Start-Process $pagina
  Fim 2
}

try {
  Expand-Archive -Path $zip -DestinationPath $tmp -Force -ErrorAction Stop
} catch {
  Write-Host ' O zip esta corrompido. Apague-o e baixe de novo.'
  Fim 3
}
$inf = Get-ChildItem $tmp -Recurse -Filter 'silabser.inf' | Select-Object -First 1
if (-not $inf) { $inf = Get-ChildItem $tmp -Recurse -Filter '*.inf' | Select-Object -First 1 }
if (-not $inf) {
  Write-Host ' Nao achei o arquivo .inf do driver dentro do zip.'
  Fim 3
}

Write-Host " Instalando $($inf.Name)..."
& pnputil.exe /add-driver "$($inf.FullName)" /install
& pnputil.exe /scan-devices *> $null      # Windows 10 2004 em diante; nos antigos so nao faz nada
Start-Sleep -Seconds 3

$portas = PortasCP
if ($portas) {
  Write-Host ''
  Write-Host ' PRONTO. Placa reconhecida:'
  $portas | ForEach-Object { Write-Host ('    ' + $_.Name) }
  Fim 0
}
if (SemDriver) {
  Write-Host ''
  Write-Host ' Driver instalado, mas a placa ainda aparece sem driver.'
  Write-Host ' Tire o USB, espere 3 s e ligue de novo.'
  Fim 4
}
Write-Host ''
Write-Host ' Driver instalado. Ligue a placa no USB (ou tire e ligue de novo).'
Fim 0
