# Installs hsrules for the current Windows user. Run it again to update.
# Wrapped in & { } so that  irm ... | iex  leaves nothing behind in your terminal.
& {
    $ErrorActionPreference = "Stop"
    $source = "https://github.com/Shriyans406/kicad-hsrules/archive/refs/heads/main.zip"
    if ($env:HSRULES_SOURCE) { $source = $env:HSRULES_SOURCE }  # used to test a local copy

    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv was not found."
    }

    Write-Host "Installing hsrules ..."
    uv tool install --force --reinstall --python 3.13 "hsrules @ $source"
    if ($LASTEXITCODE -ne 0) { throw "hsrules could not be installed. Read the message above." }
}
