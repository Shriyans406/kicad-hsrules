"""Run KiCad's own design rule check from the command line."""
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

DEFAULT = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"


def find_kicad_cli() -> str | None:
    return shutil.which("kicad-cli") or (DEFAULT if Path(DEFAULT).is_file() else None)


def run_drc(pcb) -> Counter:
    """Count KiCad DRC violations by type, e.g. Counter({'skew_out_of_range': 1})."""
    exe = find_kicad_cli()
    if exe is None:
        raise FileNotFoundError("kicad-cli was not found. Install KiCad 8 or newer, or add its bin folder to PATH.")
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "drc.rpt"
        subprocess.run([exe, "pcb", "drc", "--severity-all", "-o", str(report), str(pcb)],
                       check=True, capture_output=True, timeout=300)
        return Counter(re.findall(r"^\[(\w+)\]", report.read_text(encoding="utf-8", errors="replace"), re.M))
