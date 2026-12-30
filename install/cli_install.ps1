param(
    [Parameter(Mandatory = $true)][string]$AppDir,
    [string]$PayloadDir = "",
    [string]$SourceDir = ""
)

$ErrorActionPreference = "Stop"
$payload = if ($PayloadDir) { $PayloadDir } else { Join-Path $AppDir "payload" }
$venv = Join-Path $AppDir "venv"
$venvPython = Join-Path $venv "Scripts\python.exe"
$minVersion = [version]"3.11.5"

function Fail([string]$Message, [int]$Code) {
    [Console]::Error.WriteLine("error: " + $Message)
    exit $Code
}

function Get-PythonVersion([string]$exe) {
    try {
        $out = & $exe -c "import sys; print('.'.join(str(p) for p in sys.version_info[:3]))" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
        $line = ($out | Select-Object -Last 1).ToString().Trim()
        if ($line -match '^\d+\.\d+\.\d+$') { return [version]$line }
    } catch { }
    return $null
}

function Find-Python {
    $candidates = New-Object System.Collections.Generic.List[string]
    if ($env:OMINIS_PYTHON -and (Test-Path $env:OMINIS_PYTHON)) {
        $candidates.Add($env:OMINIS_PYTHON)
    }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py -and $py.Source) {
        foreach ($arg in @("-3.13", "-3.12", "-3.11", "-3")) {
            try {
                $exe = (& $py.Source $arg -c "import sys; print(sys.executable)" 2>$null | Select-Object -Last 1)
                if ($LASTEXITCODE -eq 0 -and $exe) {
                    $candidates.Add($exe.ToString().Trim())
                }
            } catch { }
        }
    }
    foreach ($name in @("python", "python3")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source) { $candidates.Add($cmd.Source) }
    }
    $roots = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python"),
        (Join-Path $env:ProgramFiles "Python"),
        "C:\Python313", "C:\Python312", "C:\Python311"
    )
    foreach ($root in $roots) {
        if ($root -and (Test-Path $root)) {
            $found = @(Get-ChildItem -Path $root -Filter "python.exe" -Recurse -Depth 2 -ErrorAction SilentlyContinue)
            foreach ($item in $found) { $candidates.Add($item.FullName) }
        }
    }
    $seen = @{}
    foreach ($exe in $candidates) {
        if (-not $exe) { continue }
        $clean = $exe.ToString().Trim().Trim('"')
        if (-not $clean) { continue }
        $key = $clean.ToLowerInvariant()
        if ($seen.ContainsKey($key)) { continue }
        $seen[$key] = $true
        $version = Get-PythonVersion $clean
        if ($version -and $version -ge $minVersion) {
            Write-Host ("Found Python {0}: {1}" -f $version, $clean)
            return $clean
        }
    }
    return $null
}

function Test-OminisVenv([string]$pythonExe) {
    if (-not (Test-Path $pythonExe)) { return $false }
    $version = Get-PythonVersion $pythonExe
    return [bool]($version -and $version -ge $minVersion)
}

$python = Find-Python
if (-not $python) {
    Fail ("Ominis-OSINT needs Python {0} or newer. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH') or run 'winget install Python.Python.3.12', then run this installer again." -f $minVersion) 2
}

if (-not (Test-OminisVenv $venvPython)) {
    if (Test-Path $venv) {
        Write-Host "Replacing an existing environment that is older than Python $minVersion or incomplete..."
        Remove-Item -Path $venv -Recurse -Force -ErrorAction SilentlyContinue
    }
    Write-Host "Creating isolated Python environment in $venv ..."
    & $python -m venv $venv
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPython)) {
        Fail "Could not create the Ominis Python environment. Ensure the Python 'venv' module is installed and the folder is writable." 3
    }
}

& $venvPython -m pip --version *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Bootstrapping pip in the Ominis environment ..."
    & $venvPython -m ensurepip --upgrade *> $null
    if ($LASTEXITCODE -ne 0) {
        Fail "pip is missing from the Ominis environment and ensurepip could not repair it. Reinstall Python with pip enabled and retry." 4
    }
}

if (-not (Test-Path $payload)) {
    Fail ("The payload folder was not found: {0}" -f $payload) 5
}
$requirements = Join-Path $payload "requirements.txt"
if (-not (Test-Path $requirements)) {
    Fail ("Missing dependency manifest: {0}" -f $requirements) 5
}

Write-Host "Installing hash-pinned dependencies ..."
& $venvPython -m pip install --disable-pip-version-check --no-input --require-hashes -r $requirements
if ($LASTEXITCODE -ne 0) {
    Write-Host ("error: could not install pinned Ominis dependencies (pip exit {0})." -f $LASTEXITCODE)
    Write-Host "Check your internet connection or proxy, then retry with:"
    Write-Host ("  `"{0}`" -m pip install --require-hashes -r `"{1}`"" -f $venvPython, $requirements)
    exit 6
}

$wheel = $null
foreach ($candidateDir in @($payload, (Join-Path $payload "dist"))) {
    if (Test-Path $candidateDir) {
        $found = Get-ChildItem -Path $candidateDir -Filter "ominis_osint_suite-*.whl" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($found) { $wheel = $found; break }
    }
}
if ($wheel) {
    Write-Host ("Installing {0} ..." -f $wheel.Name)
    & $venvPython -m pip install --disable-pip-version-check --no-input --no-deps --force-reinstall $wheel.FullName
} elseif ($SourceDir -and (Test-Path (Join-Path $SourceDir "setup.py"))) {
    Write-Host "Installing Ominis-OSINT from source ..."
    & $venvPython -m pip install --disable-pip-version-check --no-input --no-deps --force-reinstall $SourceDir
} else {
    Fail ("The bundled Ominis wheel is missing from {0}." -f $payload) 7
}
if ($LASTEXITCODE -ne 0) {
    Fail ("Could not install the Ominis package (pip exit {0})." -f $LASTEXITCODE) 8
}

$launcher = Join-Path $AppDir "ominis.cmd"
$launcherBody = "@echo off`r`nsetlocal`r`n`"%~dp0venv\Scripts\ominis.exe`" %*`r`n"
[System.IO.File]::WriteAllText($launcher, $launcherBody, [System.Text.Encoding]::ASCII)

# Add only this app directory to the per-user PATH once.
$target = $AppDir.TrimEnd('\')
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$parts = @()
if ($userPath) {
    $parts = @($userPath.Split(';') | Where-Object { $_ -and $_.Trim() -ne "" })
}
$already = $false
foreach ($part in $parts) {
    if ($part.Trim().Trim('"').TrimEnd('\') -ieq $target) { $already = $true; break }
}
if (-not $already) {
    $newPath = (($parts + $target) -join ';')
    [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
    Write-Host ("Added {0} to your user PATH. Open a new terminal to use 'ominis'." -f $target)
} else {
    Write-Host ("{0} is already on your user PATH." -f $target)
}

$version = & $venvPython -I -c "import ominis_src; print(ominis_src.__version__)" 2>$null
if ($LASTEXITCODE -ne 0 -or -not $version) {
    Fail "Ominis was installed but could not be imported. Run 'ominis doctor' after opening a new terminal." 9
}
Write-Host ("Installed Ominis-OSINT {0} in {1}" -f ($version | Select-Object -Last 1), $AppDir)
exit 0
