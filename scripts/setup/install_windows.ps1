<#
Installs on Windows 10 and 11 what Wayseeker needs and what is missing.

    powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup/install_windows.ps1            (may be repeated at any time)
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup/install_windows.ps1 -DryRun    (only says what it would do)

Everything comes from the official sources, first through winget, the package program of Windows: Python with two packages,
MiKTeX (the program that makes the PDFs), Git, and Chrome when neither Chrome nor Edge is there. It goes into your own user
folder wherever that is possible. For Git Windows may show its permission window; without a Yes everything else still works.
#>
param([switch]$DryRun, [switch]$Help)

# A newer PowerShell that started this one leaves its own module folders behind; the modules of this version come first.
$env:PSModulePath = "$PSHOME\Modules;$env:PSModulePath"
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$Utf8 = New-Object System.Text.UTF8Encoding $false
try { [Console]::OutputEncoding = $Utf8 } catch { }
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }
$env:PYTHONUTF8 = '1'

$Root = (Get-Item -LiteralPath (Join-Path $PSScriptRoot '..\..')).FullName
$Work = Join-Path ([IO.Path]::GetTempPath()) "wayseeker-$PID"
$Log = Join-Path $Root 'state\tmp\install.log'
$Todo = New-Object System.Collections.ArrayList
$Failed = New-Object System.Collections.ArrayList
$script:Python = ''
$script:Winget = ''
$script:LastText = @()
$script:Restart = $false
$script:RestartWindows = $false

# The packages of the two templates; what they need themselves comes with them.
$MiktexPackages = @('lm', 'microtype', 'titlesec', 'enumitem', 'parskip', 'cmap', 'babel-english', 'hyperref', 'geometry', 'xcolor', 'pdftex', 'iftex', 'fontspec')
$TexLivePackages = @('latex-bin', 'pdftex', 'lm', 'microtype', 'etoolbox', 'iftex', 'titlesec', 'enumitem', 'parskip', 'xcolor', 'hyperref', 'geometry',
                     'cmap', 'babel-english', 'hyphen-english', 'xetex', 'fontspec')

# What winget means with its numbers
$WingetSays = @{
    '-1978334964' = 'the permission window of Windows was closed or answered with No'
    '-1978334971' = 'the disk is full'
    '-1978335216' = 'there is no version for this kind of computer'
    '-1978335212' = 'winget does not find the program; its list may be out of reach'
    '-1978335215' = 'the downloaded file was not the expected one, so it was not used'
    '-1978335207' = 'an administrator has to install it'
}

function Say([string]$Text) { Write-Host $Text }

function Show-Title([string]$Text) { Write-Host ''; Write-Host "== $Text" }

function Add-Log([string]$Text) {
    if (-not $DryRun) { try { [IO.File]::AppendAllText($Log, $Text + "`r`n", $Utf8) } catch { } }
}

# Something did not work. The script goes on, and the end says it again.
function Add-Failure([string]$Text) {
    Say "   NOT DONE: $Text"
    [void]$Failed.Add($Text)
}

function Test-File([string]$Folder, [string]$Name) {
    if (-not $Folder) { return $false }
    try { return [IO.File]::Exists([IO.Path]::Combine($Folder, $Name)) } catch { return $false }
}

# For tests: WAYSEEKER_TEST_MISSING="python latex browser git winget" treats these programs as if they were not there.
function Test-Pretend([string]$Name) {
    return (("$env:WAYSEEKER_TEST_MISSING" -split '[\s,]+') -contains $Name)
}

function Join-Arguments([string[]]$List) {
    $parts = @()
    foreach ($one in $List) {
        if (($one -eq '') -or ($one -match '[\s"]')) {
            $one = ($one -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1'
            $one = '"' + $one + '"'
        }
        $parts += $one
    }
    return ($parts -join ' ')
}

# Runs a program without a window and gives its exit code. What it says goes into the log. A program that asks something gets
# no answer, and after the given number of minutes it is stopped, so that nothing waits for ever.
function Invoke-Program([string]$File, [string[]]$Arguments, [int]$Minutes = 30) {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $File
    $info.Arguments = Join-Arguments $Arguments
    $info.WorkingDirectory = $Root
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = $Utf8
    $info.StandardErrorEncoding = $Utf8
    $script:LastText = @()
    Add-Log "`r`n> $File $($info.Arguments)"
    try {
        $process = [System.Diagnostics.Process]::Start($info)
    } catch {
        $script:LastText = @("it cannot be started: $($_.Exception.Message)")
        Add-Log "$($script:LastText)"
        return -1
    }
    $process.StandardInput.Close()
    $answers = @($process.StandardOutput.ReadToEndAsync(), $process.StandardError.ReadToEndAsync())
    if ($process.WaitForExit($Minutes * 60000)) {
        $code = $process.ExitCode
    } else {
        & taskkill.exe /PID $process.Id /T /F 2>&1 | Out-Null
        $code = -2
    }
    $lines = @()
    foreach ($answer in $answers) {    # a helper that the program left running can keep its output open: not longer than ten seconds
        try { if ($answer.Wait(10000)) { $lines += @($answer.Result -split '[\r\n]+' | Where-Object { $_ -match '[A-Za-z]{3}' }) } } catch { }
    }
    if ($code -eq -2) { $lines += "stopped after $Minutes minutes" }
    $script:LastText = @($lines | Select-Object -Last 8)
    Add-Log ($lines -join "`r`n")
    Add-Log "exit code $code"
    return $code
}

function Show-LastText {
    foreach ($one in $script:LastText) { Say "   | $one" }
}

function Get-File([string]$Address, [string]$Target) {
    Say "   from $Address"
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (Test-Path -LiteralPath $curl) {
        if ((Invoke-Program $curl @('-fsSL', '--retry', '3', '--connect-timeout', '30', '-o', $Target, $Address) 30) -eq 0) { return $true }
    }
    try {
        Invoke-WebRequest -Uri $Address -OutFile $Target -UseBasicParsing -ErrorAction Stop
        return $true
    } catch {
        Say "   | $($_.Exception.Message)"
        return $false
    }
}

# A program from the internet is started only when the signature of its maker is valid.
function Test-Signature([string]$File, [string]$Maker) {
    $signature = Get-AuthenticodeSignature -LiteralPath $File
    return (($signature.Status -eq 'Valid') -and ($signature.SignerCertificate.Subject -match [regex]::Escape($Maker)))
}

# The path that programs get which are started from now on: that of the computer first, then that of the account.
function Get-NewPath {
    $parts = @([Environment]::GetEnvironmentVariable('Path', 'Machine'), [Environment]::GetEnvironmentVariable('Path', 'User'))
    return (($parts | Where-Object { $_ }) -join ';')
}

function Update-Path { $env:Path = (Get-NewPath) + ';' + $env:Path }

function Find-Winget {
    if (Test-Pretend 'winget') { return '' }
    $command = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Path }
    $alias = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\winget.exe'
    if (Test-Path -LiteralPath $alias) { return $alias }
    return ''
}

function Install-WithWinget([string]$Id, [string[]]$More, [int]$Minutes = 45) {
    if (-not $script:Winget) { return $false }
    Say "   with winget: $Id"
    $arguments = @('install', '--id', $Id, '-e', '--source', 'winget', '--silent', '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity') + $More
    foreach ($attempt in 1, 2) {
        $code = Invoke-Program $script:Winget $arguments $Minutes
        # 0 = installed; the others mean that it was there already
        if (@(0, -1978335189, -1978335135, -1978334963, -1978334962) -contains $code) { return $true }
        if ($code -eq -1978334967) { $script:RestartWindows = $true; return $true }
        if ($code -ne -1978334974) { break }
        Say '   another installation is running; waiting a minute'
        Start-Sleep -Seconds 60
    }
    Show-LastText
    if ($WingetSays.ContainsKey("$code")) { Say "   that means: $($WingetSays["$code"])" }
    return $false
}

# --- Python with its packages -------------------------------------------------------------------------------

function Find-OwnPython {
    $pattern = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python3*\python.exe'
    return @(Get-ChildItem -Path $pattern -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object { $_.FullName })
}

# Every python.exe of this computer, in the order in which they are tried: the one of the last setup, those that the word
# python means, and those that Windows knows.
function Find-Pythons {
    $found = @()
    $setup = Join-Path $Root 'state\setup.json'
    if (Test-Path -LiteralPath $setup) {
        try { $found += [string](([IO.File]::ReadAllText($setup) | ConvertFrom-Json).python) } catch { }
    }
    $found += @(Get-Command python.exe -All -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object { $_.Path })
    foreach ($hive in 'HKCU:\Software\Python\PythonCore', 'HKLM:\Software\Python\PythonCore') {
        foreach ($version in @(Get-ChildItem -Path $hive -ErrorAction SilentlyContinue | Sort-Object Name -Descending)) {
            $place = Get-ItemProperty -LiteralPath (Join-Path $version.PSPath 'InstallPath') -ErrorAction SilentlyContinue
            if ($place -and $place.ExecutablePath) { $found += [string]$place.ExecutablePath }
        }
    }
    $found += Find-OwnPython
    return @($found | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -Unique)
}

# New enough, and not the private Python of another project. The placeholder of the Microsoft Store fails here as well,
# because it cannot run anything.
function Test-Python([string]$File) {
    return ((Invoke-Program $File @('-c', 'import sys; sys.exit(0 if sys.version_info >= (3, 10) and sys.prefix == sys.base_prefix else 3)') 2) -eq 0)
}

function Test-Packages([string]$File) {
    return ((Invoke-Program $File @('-c', 'import pymupdf, tzdata') 5) -eq 0)
}

function Add-Packages([string]$File) {
    if (Test-Packages $File) { return $true }
    if (-not ($script:LastText -match 'DLL load failed')) {
        $code = Invoke-Program $File @('-m', 'pip', 'install', '--disable-pip-version-check', '--no-input', '--upgrade', '--only-binary=:all:', 'pymupdf', 'tzdata') 30
        if ($code -ne 0) { Show-LastText; return $false }
        if (Test-Packages $File) { return $true }
    }
    if ($script:LastText -match 'DLL load failed') {
        Say '   Windows lacks a part of Microsoft that many programs need (Visual C++ Redistributable). Windows may ask for permission now: choose Yes.'
        $kind = 'x64'
        if ((Invoke-Program $File @('-c', 'import sysconfig, sys; sys.exit(0 if sysconfig.get_platform() == "win-arm64" else 3)') 2) -eq 0) { $kind = 'arm64' }
        if (-not (Install-WithWinget "Microsoft.VCRedist.2015+.$kind" @() 20)) {
            $setup = Join-Path $Work 'vc_redist.exe'
            if ((Get-File "https://aka.ms/vs/17/release/vc_redist.$kind.exe" $setup) -and (Test-Signature $setup 'Microsoft Corporation')) {
                try { Start-Process -FilePath $setup -ArgumentList '/install /quiet /norestart' -Verb RunAs -Wait -ErrorAction Stop } catch { Say "   | $($_.Exception.Message)" }
            }
        }
        if (Test-Packages $File) { return $true }
    }
    Show-LastText
    return $false
}

function Select-OwnPython {
    foreach ($file in (@(Find-OwnPython) + @(Find-Pythons))) {
        if ((Test-Python $file) -and (Add-Packages $file)) { $script:Python = $file; return }
    }
}

function Install-Python {
    Show-Title 'Python, with the packages pymupdf (reads PDFs) and tzdata (time zones)'
    if (-not (Test-Pretend 'python')) {
        foreach ($file in @(Find-Pythons)) {
            if (-not (Test-Python $file)) { continue }
            if (Test-Packages $file) {
                Say "   there: $file"
            } elseif ($DryRun) {
                Say "   there: $file; would add the packages, about 25 MB"
            } else {
                Say "   $file is there; adding the packages"
                if (-not (Add-Packages $file)) { continue }
                Say '   added'
            }
            $script:Python = $file
            Set-PythonPath
            return
        }
    }
    if ($DryRun) { Say '   would install: Python 3.12 for your account and the packages, about 130 MB'; return }
    Say '   installing Python 3.12 for your account'
    if (Install-WithWinget 'Python.Python.3.12' @('--scope', 'user', '--custom', 'InstallLauncherAllUsers=0') 30) { Select-OwnPython }
    if (-not $script:Python) {
        Say '   directly from python.org'
        $kind = 'amd64'
        if ($Processor -eq 'ARM64') { $kind = 'arm64' }
        $setup = Join-Path $Work 'python-setup.exe'
        if ((Get-File "https://www.python.org/ftp/python/3.12.10/python-3.12.10-$kind.exe" $setup) -and (Test-Signature $setup 'Python Software Foundation')) {
            [void](Invoke-Program $setup @('/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_test=0', 'InstallLauncherAllUsers=0') 30)
            Select-OwnPython
        }
    }
    if ($script:Python) {
        $script:Restart = $true
        Say "   installed: $($script:Python)"
        Update-Path
        Set-PythonPath
    } else {
        Add-Failure 'Python. Without it nothing works. Look at state/tmp/install.log; often the internet connection or a company computer is the reason. By hand: https://www.python.org/downloads/ (tick "Add python.exe to PATH").'
    }
}

# The word python has to work in every window that is opened later. Where it means nothing, or only the placeholder of the
# Microsoft Store, the folder of our Python goes to the front of the path of this account.
function Set-PythonPath {
    $first = ''
    foreach ($folder in ((Get-NewPath) -split ';')) {
        $folder = [Environment]::ExpandEnvironmentVariables($folder.Trim().Trim('"'))
        if (Test-File $folder 'python.exe') { $first = $folder.TrimEnd('\'); break }
    }
    $ours = (Split-Path $script:Python).TrimEnd('\')
    if (($first -eq $ours) -or ($first -and ($first -notlike '*\Microsoft\WindowsApps'))) { return }
    if ($DryRun) { Say "   would put $ours on the path of your account, so that the word python works in every window"; return }
    try {
        $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
        $old = [string]$key.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        $key.SetValue('Path', "$ours;$ours\Scripts;$old".TrimEnd(';'), [Microsoft.Win32.RegistryValueKind]::ExpandString)
        $key.Close()
        # Setting and removing a variable makes Windows tell the other programs that something changed.
        [Environment]::SetEnvironmentVariable('WAYSEEKER_PATH_CHANGED', '1', 'User')
        [Environment]::SetEnvironmentVariable('WAYSEEKER_PATH_CHANGED', $null, 'User')
        $env:Path = "$ours;$ours\Scripts;$env:Path"
        $script:Restart = $true
        Say '   the word python works in every window that is opened from now on'
    } catch {
        Say "   the path could not be changed ($($_.Exception.Message)); Claude uses the full path of Python instead"
    }
}

# --- LaTeX: makes the PDFs ----------------------------------------------------------------------------------

function Test-Latex {
    return ((Invoke-Program $script:Python @((Join-Path $Root 'scripts\doctor.py'), '--only', 'latex') 60) -eq 0)
}

# From now on this LaTeX is taken first; then both templates are tested with it.
function Use-Latex([string]$Folder) {
    [void](Invoke-Program $script:Python @((Join-Path $Root 'scripts\setup\progress.py'), 'latex', $Folder) 2)
    return (Test-Latex)
}

function Find-Miktex {
    foreach ($base in (Join-Path $env:LOCALAPPDATA 'Programs'), $env:ProgramFiles) {
        if (Test-File $base 'MiKTeX\miktex\bin\x64\miktex.exe') { return (Join-Path $base 'MiKTeX\miktex\bin\x64') }
    }
    return ''
}

# MiKTeX fetches missing packages without asking, and those of the templates are fetched now.
function Set-Miktex([string]$Folder) {
    $miktex = Join-Path $Folder 'miktex.exe'
    [void](Invoke-Program (Join-Path $Folder 'initexmf.exe') @('--set-config-value=[MPM]AutoInstall=1') 5)
    [void](Invoke-Program $miktex @('packages', 'update-package-database') 20)
    [void](Invoke-Program $miktex @('packages', 'update') 45)
    [void](Invoke-Program $miktex (@('packages', 'require') + $MiktexPackages) 45)
    [void](Invoke-Program $miktex @('fndb', 'refresh') 10)
    [void](Invoke-Program $miktex @('fontmaps', 'configure') 10)
}

function Find-TinyTex {
    foreach ($base in $env:APPDATA, $env:ProgramData) {
        if (Test-File $base 'TinyTeX\bin\windows\pdflatex.exe') { return (Join-Path $base 'TinyTeX\bin\windows') }
    }
    return ''
}

function Set-TinyTex([string]$Folder) {
    $tlmgr = Join-Path $Folder 'tlmgr.bat'
    if ((Invoke-Program $tlmgr (@('install') + $TexLivePackages) 45) -eq 0) { return }
    [void](Invoke-Program $tlmgr @('update', '--self') 20)
    [void](Invoke-Program $tlmgr (@('install') + $TexLivePackages) 45)
}

function Install-Latex {
    Show-Title 'LaTeX, the program that makes the PDFs'
    $miktex = Find-Miktex
    $tinytex = Find-TinyTex
    $pretend = Test-Pretend 'latex'
    if ($DryRun) {
        $there = Get-Command pdflatex.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (($there -or $miktex -or $tinytex) -and -not $pretend) { Say '   there (the installation tests it with both templates)' }
        else { Say '   would install: MiKTeX for your account, about 500 MB; if that fails, TinyTeX' }
        return
    }
    if (-not $script:Python) { Add-Failure 'LaTeX, because Python is missing'; return }
    if (-not $pretend) {
        if (Test-Latex) { Say '   there, and both templates work'; return }
        if ($miktex) {
            Say '   MiKTeX is there; fetching the packages of the templates (some minutes)'
            Set-Miktex $miktex
            if (Use-Latex $miktex) { Say '   works now'; return }
        }
        if ($tinytex) {
            Say '   TinyTeX is there; fetching the packages of the templates'
            Set-TinyTex $tinytex
            if (Use-Latex $tinytex) { Say '   works now'; return }
        }
    }
    if ($script:Winget -and (-not $miktex -or $pretend)) {
        Say '   installing MiKTeX for your account (some minutes)'
        if (Install-WithWinget 'MiKTeX.MiKTeX' @('--scope', 'user') 60) {
            $miktex = Find-Miktex
            if ($miktex) {
                Update-Path
                Say '   fetching the packages of the templates (some minutes)'
                Set-Miktex $miktex
                if (Use-Latex $miktex) { Say '   installed, and both templates work'; return }
                Show-LastText
            }
        }
        Say '   MiKTeX did not work here'
    }
    Say '   installing TinyTeX for your account (some minutes)'
    foreach ($base in $env:APPDATA, $env:ProgramData) {    # the script of TinyTeX deletes an old one; it is kept beside instead
        $old = Join-Path $base 'TinyTeX'
        if (Test-Path -LiteralPath $old) { Rename-Item -LiteralPath $old -NewName ('TinyTeX-old-' + (Get-Date -Format 'yyyyMMddHHmmss')) -ErrorAction SilentlyContinue }
    }
    $setup = Join-Path $Work 'tinytex.ps1'
    if (Get-File 'https://tinytex.yihui.org/install-bin-windows.ps1' $setup) {
        [void](Invoke-Program 'powershell.exe' @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $setup) 45)
        $tinytex = Find-TinyTex
        if ($tinytex) {
            Say '   fetching the packages of the templates'
            Set-TinyTex $tinytex
            if (Use-Latex $tinytex) { Say '   installed, and both templates work'; return }
        }
    }
    Show-LastText
    Add-Failure 'LaTeX. Look at state/tmp/install.log. By hand: https://miktex.org/download (choose "Install missing packages on-the-fly: Yes"), then run this script again.'
}

# --- Browser and Git ------------------------------------------------------------------------------------------

function Find-Browser {
    foreach ($base in $env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA) {
        foreach ($place in 'Google\Chrome\Application\chrome.exe', 'Microsoft\Edge\Application\msedge.exe', 'BraveSoftware\Brave-Browser\Application\brave.exe') {
            if (Test-File $base $place) { return (Join-Path $base $place) }
        }
    }
    return ''
}

function Install-Browser {
    Show-Title 'Browser'
    $there = Find-Browser
    if ($there -and -not (Test-Pretend 'browser')) { Say "   there: $there"; return }
    if ($DryRun) { Say '   would install: Google Chrome for your account'; return }
    Say '   installing Google Chrome for your account'
    if (Install-WithWinget 'Google.Chrome.EXE' @('--scope', 'user') 20) { Say '   installed'; return }
    Say '   directly from Google. Windows may ask for permission; it works with No as well.'
    $setup = Join-Path $Work 'ChromeSetup.exe'
    if ((Get-File 'https://dl.google.com/chrome/install/latest/chrome_installer.exe' $setup) -and (Test-Signature $setup 'Google LLC')) {
        if (((Invoke-Program $setup @('/silent', '/install') 20) -eq 0) -and (Find-Browser)) { Say '   installed'; return }
        Show-LastText
    }
    Add-Failure 'Google Chrome. By hand: https://www.google.com/chrome/'
}

function Install-Git {
    Show-Title 'Git, for updates and for the command window of Claude'
    $there = ''
    if (-not (Test-Pretend 'git')) {
        $command = Get-Command git.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($command) { $there = $command.Path }
        foreach ($base in $env:ProgramFiles, (Join-Path $env:LOCALAPPDATA 'Programs')) {
            if (-not $there -and (Test-File $base 'Git\cmd\git.exe')) { $there = Join-Path $base 'Git\cmd\git.exe' }
        }
    }
    if ($there) { Say "   there: $there"; return }
    if ($DryRun) { Say '   would install: Git, about 350 MB; Windows may ask for permission'; return }
    Say '   installing Git. Windows may ask for permission now: choose Yes.'
    if (Install-WithWinget 'Git.Git' @('--scope', 'user') 30) {
        $script:Restart = $true
        Say '   installed'
    } else {
        Say '   not installed; Wayseeker works without it'
        [void]$Todo.Add('Git, if you like: https://git-scm.com/download/win (every question of its setup can stay as it is). Wayseeker works without it; only updates are easier with it.')
    }
}

# --- all together ------------------------------------------------------------------------------------------------

if ($Help) {
    Say 'Installs what Wayseeker needs and what is missing: Python with its packages, LaTeX, a browser and Git.'
    Say '    powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup/install_windows.ps1            install; may be repeated at any time'
    Say '    powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup/install_windows.ps1 -DryRun    only say what would be done'
    exit 0
}

$Processor = $env:PROCESSOR_ARCHITECTURE
try { $Processor = (Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment' -ErrorAction Stop).PROCESSOR_ARCHITECTURE } catch { }
$build = [Environment]::OSVersion.Version.Build
$system = 'Windows 10'
if ($build -ge 22000) { $system = 'Windows 11' }
Say "This computer: $system (build $build), $Processor"
Say "This folder: $Root"
if ($build -lt 17763) { Say 'This Windows is older than Claude Code supports. Install the Windows updates first.' }

if ($DryRun) {
    Say 'This is a dry run: nothing is installed or changed.'
} else {
    try {
        [void][IO.Directory]::CreateDirectory((Split-Path $Log))
        [void][IO.Directory]::CreateDirectory($Work)
        [IO.File]::AppendAllText($Log, "`r`n===== install_windows.ps1: $(Get-Date -Format 's') =====`r`n", $Utf8)
    } catch {
        Say "Nothing can be written into $Root. Move the folder to a place of your own, for example $env:USERPROFILE\wayseeker."
        exit 1
    }
    Say 'Details stand in state/tmp/install.log'
}

$script:Winget = Find-Winget
if (-not $script:Winget -and -not $DryRun) {
    try { Add-AppxPackage -RegisterByFamilyName -MainPackage 'Microsoft.DesktopAppInstaller_8wekyb3d8bbwe' -ErrorAction Stop } catch { Add-Log $_.Exception.Message }
    $script:Winget = Find-Winget
}
if (-not $script:Winget) { Say 'winget, the package program of Windows, is not there; the programs come directly from their makers instead.' }

Install-Python
Install-Latex
Install-Browser
Install-Git

if ($DryRun) {
    Show-Title 'At the end'
    Say '   would switch the safety checks on, run the doctor and list what only you can do'
    Say ''
    Say 'RESULT: DRY RUN, nothing was changed'
    exit 0
}

Remove-Item -LiteralPath $Work -Recurse -Force -ErrorAction SilentlyContinue
Show-Title 'Safety checks and doctor'
$ready = $false
if ($script:Python) {
    & $script:Python (Join-Path $Root 'scripts\setup\enable_hooks.py')
    if ($LASTEXITCODE -eq 0) {
        & $script:Python (Join-Path $Root 'scripts\doctor.py')
        $ready = ($LASTEXITCODE -eq 0)
    }
}
if ($ready) {
    foreach ($step in '1', '2') { & $script:Python (Join-Path $Root 'scripts\setup\progress.py') 'done' $step | Out-Null }
}
if ($script:RestartWindows) { [void]$Todo.Add('Restart the computer: one of the programs asks for it.') }
if ($script:Restart) {
    [void]$Todo.Add('Close the Claude app completely (right-click its sign beside the clock, then Quit; closing the window is not enough) and start it again. Only then it knows the new programs.')
}
if ($ready) {
    [void]$Todo.Add("In the Claude app: choose Code, then Local, then this folder, and trust it: $Root`r`n   Then type: /setup")
}
Show-Title 'What only you can do'
$number = 0
foreach ($one in $Todo) { $number++; Say "$number. $one" }
if ($Failed.Count) {
    Show-Title 'Not done'
    foreach ($one in $Failed) { Say "- $one" }
}
Say ''
if (-not $ready) {
    Say 'RESULT: NOT FINISHED. Run this script again; it goes on where it stopped.'
    exit 1
}
$how = 'OK'
if ($script:Restart -or $script:RestartWindows) { $how = 'OK, RESTART NEEDED' }
Say "RESULT: $how. Python for Claude: $($script:Python)"
exit 0
