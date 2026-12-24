# Removes hsrules. Your boards, rules files and hsrules.toml stay where they are.
& {
    $ErrorActionPreference = "Stop"
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv was not found, so there is nothing installed by install.ps1 to remove."
    }
    uv tool uninstall hsrules
    if ($LASTEXITCODE -ne 0) { throw "hsrules could not be removed. Read the message above." }
    Write-Host "hsrules is removed." -ForegroundColor Green
}
