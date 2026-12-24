import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
windows = pytest.mark.skipif(os.name != "nt", reason="the installer is for Windows")


def run_script(name, folder, uv_exit=0, with_uv=True):
    """Run a script the way  irm ... | iex  does, with stand-ins for uv and hsrules that log their words."""
    log = folder / "log.txt"
    if with_uv:
        (folder / "uv.cmd").write_text(
            f'@echo off\r\necho uv %*>>"{log}"\r\nif "%2"=="dir" echo {folder}\r\nexit /b {uv_exit}\r\n')
    (folder / "hsrules.cmd").write_text(f'@echo off\r\necho hsrules %*>>"{log}"\r\necho hsrules, version 9.9.9\r\n')
    env = {**os.environ, "PATH": f"{folder};{os.environ['SystemRoot']}\\System32", "HSRULES_SOURCE": ""}
    command = f"Get-Content -Raw '{ROOT / name}' | Invoke-Expression; Write-Host 'terminal still open'"
    powershell = shutil.which("powershell")
    r = subprocess.run([powershell, "-NoProfile", "-Command", command], env=env, capture_output=True, text=True,
                       timeout=60)
    return r, log.read_text() if log.exists() else ""


@pytest.mark.parametrize("name", ["install.ps1", "uninstall.ps1"])
def test_scripts_are_plain_ascii_and_never_close_the_terminal(name):
    text = (ROOT / name).read_text(encoding="ascii")  # Windows PowerShell 5.1 garbles anything else
    assert not any(line.strip().startswith("exit") for line in text.splitlines())


@windows
def test_install_gets_the_newest_copy_from_github(tmp_path):
    r, log = run_script("install.ps1", tmp_path)
    assert r.returncode == 0, r.stderr
    assert "tool install --force --reinstall --python 3.13" in log
    assert "github.com/Shriyans406/kicad-hsrules/archive/refs/heads/main.zip" in log


@windows
def test_a_failed_install_says_so(tmp_path):
    r, _ = run_script("install.ps1", tmp_path, uv_exit=1)
    assert "could not be installed" in r.stderr


@windows
def test_uv_is_fetched_when_it_is_missing(tmp_path, monkeypatch):
    home = tmp_path / "uvhome"
    home.mkdir()
    # a stand-in for the download: it only drops a uv where the real one would go
    (tmp_path / "powershell.cmd").write_text(
        f'@echo off\r\necho @echo off^& if "%%2"=="dir" echo {tmp_path}>"{home}\\uv.cmd"\r\n')
    monkeypatch.setenv("UV_INSTALL_DIR", str(home))
    r, _ = run_script("install.ps1", tmp_path, with_uv=False)
    assert r.returncode == 0, r.stderr
    assert "Getting uv" in r.stdout and (home / "uv.cmd").exists()


@windows
def test_no_uv_and_no_download_is_explained(tmp_path, monkeypatch):
    (tmp_path / "powershell.cmd").write_text("@echo off\r\n")
    monkeypatch.setenv("UV_INSTALL_DIR", str(tmp_path / "nothing"))
    r, _ = run_script("install.ps1", tmp_path, with_uv=False)
    assert "uv could not be installed" in r.stderr


@windows
def test_hsrules_works_straight_away(tmp_path):
    r, log = run_script("install.ps1", tmp_path)  # its folder is already on the PATH
    assert "hsrules --version" in log and "Done." in r.stdout and "terminal still open" in r.stdout
    assert "update-shell" not in log


@windows
def test_a_folder_missing_from_the_path_is_added(tmp_path):
    tools = tmp_path / "tools"
    tools.mkdir()
    (tmp_path / "uv.cmd").write_text(
        f'@echo off\r\necho uv %*>>"{tmp_path / "log.txt"}"\r\nif "%2"=="dir" echo {tools}\r\n')
    (tools / "hsrules.cmd").write_text("@echo off\r\n")
    r, log = run_script("install.ps1", tmp_path, with_uv=False)
    assert r.returncode == 0, r.stderr
    assert "uv tool update-shell" in log


@windows
def test_uninstall_removes_the_tool(tmp_path):
    r, log = run_script("uninstall.ps1", tmp_path)
    assert "uv tool uninstall hsrules" in log and "hsrules is removed" in r.stdout


def test_github_tries_the_real_install_on_windows():
    import yaml
    job = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())["jobs"]["windows-install"]
    assert job["runs-on"] == "windows-latest"
    assert "install.ps1 | Invoke-Expression" in job["steps"][-1]["run"]


def test_doctor_gives_the_update_command_on_one_line():
    from click.testing import CliRunner

    from hsrules import __version__
    from hsrules.cli import UPDATE, main
    r = CliRunner().invoke(main, ["doctor"])
    assert __version__ in r.output and UPDATE in r.output.splitlines()
    assert "Shriyans406/kicad-hsrules/main/install.ps1" in UPDATE
