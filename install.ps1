# Installs hsrules for the current Windows user. Run it again to update.
# Wrapped in & { } so that  irm ... | iex  leaves nothing behind in your terminal.
& {
    $ErrorActionPreference = "Stop"
    $source = "https://github.com/Shriyans406/kicad-hsrules/archive/refs/heads/main.zip"
    if ($env:HSRULES_SOURCE) { $source = $env:HSRULES_SOURCE }  # used to test a local copy

    # uv brings its own Python, so nothing else has to be installed first
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Write-Host "Getting uv, the tool that installs hsrules ..."
        # in its own PowerShell, so that uv's script cannot close this window
        powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
        $uvHome = if ($env:UV_INSTALL_DIR) { $env:UV_INSTALL_DIR } else { Join-Path $HOME ".local\bin" }
        $env:Path = "$uvHome;$env:Path"
        if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
            throw "uv could not be installed. Check your internet connection and run this again."
        }
    }

    Write-Host "Installing hsrules ..."
    uv tool install --force --reinstall --python 3.13 "hsrules @ $source"
    if ($LASTEXITCODE -ne 0) { throw "hsrules could not be installed. Read the message above." }

    $bin = "$(uv tool dir --bin)".Trim()
    if (($env:Path -split ";") -notcontains $bin) {
        uv tool update-shell           # remembers the folder for new terminals
        $env:Path = "$bin;$env:Path"   # and makes it work in this one
    }
    & (Join-Path $bin "hsrules") --version
    if ($LASTEXITCODE -ne 0) { throw "hsrules was installed but does not start." }
    Write-Host ""
    Write-Host "Done. Go to your KiCad project folder and type:  hsrules" -ForegroundColor Green
}
