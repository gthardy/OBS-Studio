<#
One-command OBS studio setup for Windows: horizontal 16:9 + vertical 9:16, recorded together.
The Windows twin of setup_studio.sh. On a Mac it hands off to setup_studio.sh.

  setup.cmd                                                   (double-click, or run it in this folder)
  powershell -ExecutionPolicy Bypass -File setup_studio.ps1   (same thing)

What it does (safe to re-run):
  1. Installs OBS Studio if missing (official GitHub release, checksum-verified; asks for admin once)
  2. Turns on the OBS WebSocket server with a password
  3. Installs the plugins (checksum-verified) into C:\ProgramData\obs-studio\plugins: Aitum Vertical, Draw, Background Removal
  4. Launches OBS and builds the scenes, layouts, drawing layer and recording settings
  5. Restarts OBS once to link scenes and sync vertical recording
  6. Installs AutoHotkey (portable, per-user) and the hotkey pickers: Ctrl+Alt+D (draw tools), Ctrl+Alt+S (monitor)

Keep this file ASCII: Windows PowerShell 5.1 misreads UTF-8 without a BOM.
#>
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # PowerShell 5.1 downloads crawl with the progress bar on
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$Here = $PSScriptRoot

# Platform: PowerShell 7 also runs on macOS, so hand a Mac off to the bash script.
if ($PSVersionTable.PSVersion.Major -ge 6 -and -not $IsWindows) {
    if ($IsMacOS) { & bash (Join-Path $Here 'setup_studio.sh'); exit $LASTEXITCODE }
    Write-Host 'ERROR: This setup supports Windows and macOS only.' -ForegroundColor Red; exit 1
}
$arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
if ($arch -ne 'AMD64') {
    Write-Host "ERROR: This setup needs 64-bit Intel/AMD Windows (found $arch). The plugins have no ARM build." -ForegroundColor Red; exit 1
}

$ObsVersion  = '33.0.3'
$ObsSha      = '700be33c01468c2a1e43820bbcc49ba914f570f0f82250022bb680fba43b2a67'  # Windows-x64-Installer.exe
$VertVersion = '1.6.8'
$VertSha     = '99d09889e1fd2a2418dfe81140567b73efe8d032561603593de1597f8d7c46f6'  # windows-programdata.zip
$DrawVersion = '0.3.3'
$DrawSha     = 'e49612b967f3af1fba772bd237ea8a36c652db171e748bbf424f254f7ad15b47'  # windows-programdata.zip
$BgrVersion  = '1.4.1'    # not 1.5.0: that pre-release can't load its model
$BgrSha      = '7f9c0118c348111bf384c71e23fd056fd26e999bce90132d91db3017c6fa1b94'  # windows-x64.zip
$AhkVersion  = '2.0.33'
$AhkSha      = '6764462eef507850500c372453841512da503d9bfdabe0130f8fb6ddc8af6b49'  # portable zip

# OBS records its install folder in the registry; fall back to the default location.
$ObsHome = (Get-ItemProperty 'HKLM:\SOFTWARE\OBS Studio' -ErrorAction SilentlyContinue).'(default)'
if (-not $ObsHome) {
    $pf = if ($env:ProgramW6432) { $env:ProgramW6432 } else { $env:ProgramFiles }
    $ObsHome = Join-Path $pf 'obs-studio'
}
$ObsExe    = Join-Path $ObsHome 'bin\64bit\obs64.exe'
$ObsDir    = Join-Path $env:APPDATA 'obs-studio'
$WsConfig  = Join-Path $ObsDir 'plugin_config\obs-websocket\config.json'
$PluginDir = Join-Path $env:ProgramData 'obs-studio\plugins'  # per-machine plugin folder; no admin needed
$PickDir   = Join-Path $env:LOCALAPPDATA 'OBS-Studio-Pickers'
$Work      = Join-Path ([IO.Path]::GetTempPath()) ('obs-setup-' + [guid]::NewGuid())

function Write-Step($Msg) { Write-Host "`n==> $Msg" -ForegroundColor Cyan }
function Stop-Setup($Msg) { throw $Msg }
function Write-Utf8($Path, $Text) { [IO.File]::WriteAllText($Path, $Text, (New-Object Text.UTF8Encoding $false)) }  # OBS wants no BOM

function Get-Download($Url, $Out) {
    for ($i = 1; $i -le 3; $i++) {
        try { Invoke-WebRequest -Uri $Url -OutFile $Out -UseBasicParsing; return }
        catch { if ($i -eq 3) { Stop-Setup "Download failed: $Url ($($_.Exception.Message))" }; Start-Sleep 2 }
    }
}
function Assert-Checksum($File, $Sha) {
    if ((Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash.ToLower() -ne $Sha) {
        Stop-Setup "checksum mismatch for $(Split-Path $File -Leaf)"
    }
}
function Test-ObsPort {
    $c = New-Object Net.Sockets.TcpClient
    try { $c.Connect('127.0.0.1', 4455); $true } catch { $false } finally { $c.Close() }
}
function Stop-Obs {
    if (-not (Get-Process obs64 -ErrorAction SilentlyContinue)) { return }
    # A normal close, not a kill: OBS saves its scenes and settings on the way out.
    Get-Process obs64 -ErrorAction SilentlyContinue | ForEach-Object { [void]$_.CloseMainWindow() }
    for ($i = 0; $i -lt 30; $i++) {
        if (-not (Get-Process obs64 -ErrorAction SilentlyContinue)) { return }
        Start-Sleep 1
    }
    Stop-Setup "OBS didn't close. Close it (File > Exit, or right-click its tray icon > Exit) and re-run."
}
function Start-Obs {
    # OBS has to start from its own bin folder or it can't find its files.
    Start-Process -FilePath $ObsExe -WorkingDirectory (Split-Path $ObsExe) `
        -ArgumentList '--disable-missing-files-check', '--disable-updater'
    for ($i = 0; $i -lt 120; $i++) {
        if (Test-ObsPort) { Start-Sleep 3; return }
        Start-Sleep 1
    }
    Stop-Setup ("OBS didn't open its WebSocket. If OBS is showing a question (safe mode, firewall), " +
                "answer it, close OBS and re-run.")
}
function Install-Plugin($Label, $Name, $Url, $Sha) {
    $dest = Join-Path $PluginDir $Name
    if (Test-Path $dest) { Write-Step "$Label already installed"; return }
    Write-Step "Installing $Label"
    $zip = Join-Path $Work "$Name.zip"
    Get-Download $Url $zip
    Assert-Checksum $zip $Sha
    $x = Join-Path $Work "$Name.x"
    Expand-Archive -LiteralPath $zip -DestinationPath $x -Force
    $src = Join-Path $x $Name   # every zip holds <name>\bin\64bit\<name>.dll + <name>\data
    if (-not (Test-Path (Join-Path $src "bin\64bit\$Name.dll"))) { Stop-Setup "$Name not found inside its download" }
    New-Item -ItemType Directory -Force $PluginDir | Out-Null
    Copy-Item -Recurse -LiteralPath $src -Destination $dest
}
function Invoke-Builder($Step) {
    & $Uv run -q --with obsws-python python (Join-Path $Here 'build_studio.py') $Step
    if ($LASTEXITCODE -ne 0) { Stop-Setup "build_studio.py $Step failed (see above)." }
}

New-Item -ItemType Directory $Work | Out-Null
$code = 0
try {
    # 1. OBS --------------------------------------------------------------------
    if (Test-Path $ObsExe) {
        Write-Step "OBS already installed ($((Get-Item $ObsExe).VersionInfo.ProductVersion))"
    } else {
        Write-Step "Downloading OBS $ObsVersion"
        $inst = Join-Path $Work 'obs-installer.exe'
        Get-Download "https://github.com/obsproject/obs-studio/releases/download/$ObsVersion/OBS-Studio-$ObsVersion-Windows-x64-Installer.exe" $inst
        Assert-Checksum $inst $ObsSha
        Write-Step 'Installing OBS (click Yes on the Windows admin prompt)'
        try { $p = Start-Process -FilePath $inst -ArgumentList '/S' -Verb RunAs -Wait -PassThru }
        catch { Stop-Setup 'Installing OBS needs admin approval. Re-run and click Yes.' }
        $ObsHome = (Get-ItemProperty 'HKLM:\SOFTWARE\OBS Studio' -ErrorAction SilentlyContinue).'(default)'
        if ($ObsHome) { $ObsExe = Join-Path $ObsHome 'bin\64bit\obs64.exe' }
        if ($p.ExitCode -ne 0 -or -not (Test-Path $ObsExe)) { Stop-Setup "The OBS installer failed (exit code $($p.ExitCode))." }
    }
    Stop-Obs

    # 2. WebSocket --------------------------------------------------------------
    Write-Step 'Turning on the OBS WebSocket'
    New-Item -ItemType Directory -Force (Split-Path $WsConfig) | Out-Null
    $cfg = $null
    if (Test-Path $WsConfig) { $cfg = Get-Content -Raw $WsConfig | ConvertFrom-Json }
    if (-not $cfg) { $cfg = New-Object psobject }
    $Pw = $env:OBS_WEBSOCKET_PASSWORD
    if (-not $Pw -and $cfg.PSObject.Properties['server_password']) { $Pw = $cfg.server_password }
    if (-not $Pw) {
        $chars = [char[]]'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
        $bytes = New-Object byte[] 16
        [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
        $Pw = -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
    }
    $set = [ordered]@{ server_enabled = $true; auth_required = $true; server_password = $Pw; server_port = 4455
                       first_load = $false; alerts_enabled = $false }
    foreach ($k in $set.Keys) { $cfg | Add-Member -NotePropertyName $k -NotePropertyValue $set[$k] -Force }
    Write-Utf8 $WsConfig ($cfg | ConvertTo-Json)
    $env:OBS_WEBSOCKET_PASSWORD = $Pw
    # Saved for your Windows user (new terminals and Claude Code pick it up); never written into this repo.
    [Environment]::SetEnvironmentVariable('OBS_WEBSOCKET_PASSWORD', $Pw, 'User')

    # Skip OBS's first-run auto-configuration wizard on a fresh install.
    $userIni = Join-Path $ObsDir 'user.ini'
    if (-not (Test-Path $userIni)) { Write-Utf8 $userIni "[General]`nFirstRun=true`n" }

    # 3. Plugins ---------------------------------------------------------------
    Install-Plugin "Aitum Vertical $VertVersion" 'vertical-canvas' `
        "https://github.com/Aitum/obs-vertical-canvas/releases/download/$VertVersion/vertical-canvas-windows-programdata.zip" $VertSha
    Install-Plugin "Draw $DrawVersion" 'draw-dock' `
        "https://github.com/exeldro/obs-draw/releases/download/$DrawVersion/draw-dock-$DrawVersion-windows-programdata.zip" $DrawSha
    Install-Plugin "Background Removal $BgrVersion" 'obs-backgroundremoval' `
        "https://github.com/royshil/obs-backgroundremoval/releases/download/$BgrVersion/obs-backgroundremoval-$BgrVersion-windows-x64.zip" $BgrSha

    # 4. Build ------------------------------------------------------------------
    $Uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
    if (-not $Uv) {
        Write-Step 'Installing uv (runs the Python builder)'
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex'
        $env:Path = (Join-Path $env:USERPROFILE '.local\bin') + ';' + $env:Path
        $Uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
        if (-not $Uv) { Stop-Setup "uv didn't install. Install it from https://docs.astral.sh/uv/ and re-run." }
    }
    Write-Step 'Starting OBS (if Windows asks about the firewall, Cancel is fine: only this PC talks to OBS)'
    Start-Obs
    Write-Step 'Building scenes and recording settings'
    Invoke-Builder build

    # 5. Finalize (needs OBS closed) --------------------------------------------
    Write-Step 'Linking scenes and syncing vertical recording'
    Stop-Obs
    Invoke-Builder finalize
    Start-Obs

    # 6. Hotkey pickers (AutoHotkey) --------------------------------------------
    $Ahk = Join-Path $PickDir 'AutoHotkey\AutoHotkey64.exe'
    if (Test-Path $Ahk) {
        Write-Step 'AutoHotkey already installed'
    } else {
        Write-Step "Installing AutoHotkey $AhkVersion"
        $zip = Join-Path $Work 'ahk.zip'
        Get-Download "https://github.com/AutoHotkey/AutoHotkey/releases/download/v$AhkVersion/AutoHotkey_$AhkVersion.zip" $zip
        Assert-Checksum $zip $AhkSha
        Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $PickDir 'AutoHotkey') -Force
    }
    Copy-Item -Force (Join-Path $Here 'windows\obs_picker.ahk'), (Join-Path $Here 'windows\obs_picker.py') $PickDir
    # UTF-16: the Windows INI reader AutoHotkey uses handles any characters in the path.
    [IO.File]::WriteAllText((Join-Path $PickDir 'obs_picker.ini'), "[paths]`r`nuv=$Uv`r`n", [Text.Encoding]::Unicode)
    $script = Join-Path $PickDir 'obs_picker.ahk'
    # Start at sign-in, then (re)start now: the script replaces a running copy of itself.
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Startup')) 'OBS Pickers.lnk'))
    $lnk.TargetPath = $Ahk
    $lnk.Arguments = "`"$script`""
    $lnk.WorkingDirectory = $PickDir
    $lnk.Save()
    Start-Process -FilePath $Ahk -ArgumentList "`"$script`"" -WorkingDirectory $PickDir

    $rec = Join-Path ([Environment]::GetFolderPath('MyVideos')) 'OBS'
    Write-Step "Done. Press Start Recording: files go to $rec\Horizontal and $rec\Vertical."
    Write-Host @'
  - Vertical preview: Docks menu -> turn on the three 'Vertical' docks.
  - Ctrl+Alt+S: pick which monitor to share (switches to Screen Share).
  - Ctrl+Alt+D: pick a draw tool (opens the Draw panel; draw inside that panel).
    7 = Clear (closes the panel), 6 = Off.
  - Background blur is installed but off (Webcam -> Filters -> Background Blur).
  - Open a new terminal before using Claude here, so it sees the OBS password.
'@
} catch {
    Write-Host "`nERROR: $($_.Exception.Message)" -ForegroundColor Red
    $code = 1
} finally {
    Remove-Item -Recurse -Force $Work -ErrorAction SilentlyContinue
}
exit $code
