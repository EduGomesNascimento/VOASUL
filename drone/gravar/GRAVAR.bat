@echo off
setlocal EnableExtensions EnableDelayedExpansion
title Gravar firmware - drone VoaSul VS-1
cd /d "%~dp0"

rem ==========================================================================
rem  Grava o firmware do drone (ESP32) ou da estacao terra (ESP32-C3).
rem  Basta dar dois cliques. Precisa de: cabo USB de DADOS e o driver da placa
rem  (CH340 ou CP210x) instalado.
rem
rem  O esptool e procurado nesta ordem:
rem    1. esptool\esptool.exe ao lado deste arquivo (ja vem no zip)
rem    2. esptool baixado antes por este .bat
rem    3. esptool instalado no PATH
rem    4. Python com esptool (instala com pip se faltar)
rem    5. baixa o esptool oficial da Espressif (precisa de internet)
rem
rem  Sem blocos entre parenteses com caminhos dentro: a pasta pode se chamar
rem  "firmware_VS1 (1)" e o parentese do nome quebraria o bloco.
rem ==========================================================================

set "BIN_DRONE=%~dp0binarios\drone_esp32_COMPLETO_0x0.bin"
set "BIN_TERRA=%~dp0binarios\terra_esp32c3_COMPLETO_0x0.bin"
set "BIN_FONTE=%~dp0binarios\drone_esp32_MODO_FONTE_COMPLETO_0x0.bin"
set "ET_VER=v5.1.0"
set "ET_URL=https://github.com/espressif/esptool/releases/download/%ET_VER%/esptool-%ET_VER%-windows-amd64.zip"
set "ET_CACHE=%LOCALAPPDATA%\voasul-esptool"

call :acha_esptool
if not defined ET goto sem_esptool

rem Tem um CP2102 ligado sem driver? Oferece instalar logo de cara.
if not exist "%~dp0driver_cp210x.ps1" goto menu
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0driver_cp210x.ps1" -SoVerificar
if not errorlevel 1 goto menu
echo.
echo  A placa esta ligada, mas o Windows NAO tem o driver do chip USB dela - CP2102.
echo  Sem ele nao aparece porta COM e nao da para gravar.
set "CONF="
set /p "CONF=Baixar e instalar o driver agora? S/N: "
if /i "%CONF%"=="S" goto driver

:menu
cls
echo ==========================================================
echo   GRAVAR FIRMWARE - DRONE VOASUL VS-1
echo ==========================================================
echo.
echo   [1] Drone          - ESP32 DevKit 38 pinos
echo   [2] Estacao terra  - ESP32-C3 Super Mini
echo   [3] Apagar a memoria do drone   - ESP32
echo   [4] Apagar a memoria da terra   - ESP32-C3
echo   [5] Ver as portas USB/COM
echo   [6] Instalar o driver USB da placa - CP2102 / CP210x
echo   [7] Ver as mensagens do ESP - monitor serial
echo   [8] Drone MODO FONTE - motores limitados, para testar com fonte fraca
echo   [0] Sair
echo.
set "OPC="
set /p "OPC=Escolha e aperte ENTER: "
if "%OPC%"=="1" goto drone
if "%OPC%"=="2" goto terra
if "%OPC%"=="3" goto apaga_drone
if "%OPC%"=="4" goto apaga_terra
if "%OPC%"=="5" goto portas
if "%OPC%"=="6" goto driver
if "%OPC%"=="7" goto monitor
if "%OPC%"=="8" goto fonte
if "%OPC%"=="0" goto fim
goto menu

:drone
set "CHIP=esp32"
set "ARQ=%BIN_DRONE%"
set "NOME=DRONE - ESP32"
goto grava

:fonte
set "CHIP=esp32"
set "ARQ=%BIN_FONTE%"
set "NOME=DRONE MODO FONTE - ESP32"
goto grava

:terra
set "CHIP=esp32c3"
set "ARQ=%BIN_TERRA%"
set "NOME=ESTACAO TERRA - ESP32-C3"
goto grava

:grava
if exist "%ARQ%" goto tem_arquivo
echo.
echo  [ERRO] Nao achei o arquivo:
echo         !ARQ!
echo  Ele tem de estar na pasta "binarios", ao lado deste .bat.
goto volta

:tem_arquivo
call :pede_porta
echo.
echo  Gravando %NOME%...
echo  Nao desligue o cabo ate aparecer "PRONTO".
echo.
%ET% --chip %CHIP% %PORTA_ARG% -b 460800 write-flash 0x0 "%ARQ%"
if not errorlevel 1 goto gravou
echo.
echo  Falhou em alta velocidade. Tentando de novo, mais devagar...
echo  DICA: se continuar falhando, SEGURE o botao BOOT da placa agora
echo        e so solte quando a gravacao comecar.
if /i "%CHIP%"=="esp32c3" echo        No C3: segure BOOT, aperte e solte RESET, solte BOOT.
echo.
timeout /t 3 >nul
%ET% --chip %CHIP% %PORTA_ARG% -b 115200 write-flash 0x0 "%ARQ%"
if not errorlevel 1 goto gravou
echo.
echo  [ERRO] A gravacao nao deu certo. Confira:
echo    - o cabo e de DADOS? Cabo so de carga nao grava.
echo    - o driver da placa esta instalado? Opcao 5 mostra as portas, opcao 6 instala o do CP2102.
echo    - a placa escolhida no menu e a certa? Drone = ESP32, terra = ESP32-C3.
echo    - nenhum outro programa esta usando a porta: monitor serial, Arduino IDE...
goto volta

:gravou
echo.
echo ==========================================================
echo   PRONTO: %NOME% gravado.
echo ==========================================================
if /i "%CHIP%"=="esp32c3" goto gravou_terra
echo   Desligue o USB, ligue a bateria com o drone NIVELADO e sem
echo   encostar: o LED pisca rapido uns 3 s calibrando.
goto volta
:gravou_terra
echo   Plugue a terra no celular e entre na rede VOASUL-TERRA,
echo   senha voar1234, endereco 192.168.4.1
goto volta

:apaga_drone
set "CHIP=esp32"
set "NOME=DRONE - ESP32"
goto apaga

:apaga_terra
set "CHIP=esp32c3"
set "NOME=ESTACAO TERRA - ESP32-C3"
goto apaga

:apaga
echo.
echo  Isto apaga TUDO da memoria do %NOME%.
echo  Use so se a placa estiver travada. Depois grave o firmware de novo.
set "CONF="
set /p "CONF=Digite S para confirmar: "
if /i not "%CONF%"=="S" goto menu
call :pede_porta
%ET% --chip %CHIP% %PORTA_ARG% erase-flash
if errorlevel 1 goto apaga_falhou
echo  Memoria apagada. Agora grave o firmware pelo menu.
goto volta
:apaga_falhou
echo  [ERRO] Nao apagou. Segure o BOOT da placa e tente de novo.
goto volta

:portas
echo.
echo  Portas COM encontradas:
powershell -NoProfile -Command "$p = Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match '\(COM\d+\)' }; if ($p) { $p | ForEach-Object { '   ' + $_.Name } } else { '   nenhuma' }"
echo.
echo  CP210x ou CH340 = sua placa. Se nao aparece nada com a placa ligada:
echo    - troque o cabo; muitos so carregam.
echo    - CP2102 / CP210x: a opcao 6 baixa e instala o driver.
echo    - CH340: driver em wch-ic.com - procure CH341SER.
goto volta

:monitor
echo.
echo  Mostra o que o ESP escreve pelo USB: rede criada, drone achado, erros.
echo  Feche o GRAVAR antes de usar o monitor de outro programa. Para sair: Ctrl+C.
call :pede_porta
set "MP=%PORTA%"
if not defined MP for /f "delims=" %%P in ('powershell -NoProfile -Command "[System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object | Select-Object -Last 1"') do set "MP=%%P"
if not defined MP goto monitor_sem
echo.
echo  Lendo %MP% a 115200. Aperte o botao RESET/EN da placa para ver o boot.
echo.
powershell -NoProfile -Command "$p = New-Object System.IO.Ports.SerialPort '%MP%',115200; $p.DtrEnable = $false; $p.RtsEnable = $false; $p.ReadTimeout = 500; try { $p.Open() } catch { Write-Host ' [ERRO] Nao abriu a porta:' $_.Exception.Message; exit 1 }; while ($true) { try { Write-Host $p.ReadLine() } catch [System.TimeoutException] { } }"
goto volta
:monitor_sem
echo  [ERRO] Nenhuma porta COM. Ligue a placa no USB ou instale o driver - opcao 6.
goto volta

:driver
if exist "%~dp0driver_cp210x.ps1" goto driver_roda
echo.
echo  [ERRO] Falta o arquivo driver_cp210x.ps1 ao lado deste .bat.
goto volta
:driver_roda
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0driver_cp210x.ps1"
goto volta

:volta
echo.
pause
goto menu

rem -------------------------------------------------------------------------
:pede_porta
set "PORTA="
set "PORTA_ARG="
echo.
echo  Portas COM agora:
powershell -NoProfile -Command "[System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object | ForEach-Object { '   ' + $_ }"
echo.
echo  Digite a porta, por exemplo COM5, ou so ENTER para achar sozinho.
set /p "PORTA=Porta: "
if defined PORTA set "PORTA_ARG=--port %PORTA%"
exit /b 0

rem -------------------------------------------------------------------------
:acha_esptool
set "ET="
if exist "%~dp0esptool\esptool.exe" set ET="%~dp0esptool\esptool.exe"
if defined ET exit /b 0
if exist "%ET_CACHE%\esptool.exe" set ET="%ET_CACHE%\esptool.exe"
if defined ET exit /b 0
where esptool >nul 2>&1
if not errorlevel 1 set "ET=esptool"
if defined ET exit /b 0
call :tenta_python py
if defined ET exit /b 0
call :tenta_python python
if defined ET exit /b 0
echo Baixando o esptool oficial da Espressif - %ET_VER%, cerca de 60 MB...
if not exist "%ET_CACHE%" mkdir "%ET_CACHE%"
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; $z=Join-Path $env:TEMP 'esptool_voasul.zip'; $d=Join-Path $env:TEMP 'esptool_voasul'; Invoke-WebRequest -Uri '%ET_URL%' -OutFile $z; Expand-Archive -Path $z -DestinationPath $d -Force; Copy-Item (Get-ChildItem $d -Recurse -Filter esptool.exe | Select-Object -First 1).FullName (Join-Path $env:LOCALAPPDATA 'voasul-esptool\esptool.exe'); Remove-Item $z"
if exist "%ET_CACHE%\esptool.exe" set ET="%ET_CACHE%\esptool.exe"
exit /b 0

:tenta_python
%1 -c "import sys" >nul 2>&1
if errorlevel 1 exit /b 0
%1 -m esptool version >nul 2>&1
if not errorlevel 1 goto python_ok
echo Instalando o esptool pelo Python...
%1 -m pip install --user esptool
%1 -m esptool version >nul 2>&1
if errorlevel 1 exit /b 0
:python_ok
set "ET=%1 -m esptool"
exit /b 0

:sem_esptool
echo.
echo  [ERRO] Nao consegui o esptool.
echo  Baixe manualmente em https://github.com/espressif/esptool/releases
echo  o arquivo esptool-...-windows-amd64.zip e coloque o esptool.exe numa
echo  pasta "esptool" ao lado deste .bat.
echo.
pause
goto fim

:fim
endlocal
exit /b 0
