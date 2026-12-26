# hsrules

Check your fast KiCad signals before the board is made.

USB, Ethernet, PCIe and DDR3 wires have limits that are easy to break and hard to spot. hsrules works beside KiCad: it finds those wires on your board, writes design rules for KiCad, checks what you have drawn and tells you in plain words what to fix. It never changes your board file.

![The hsrules screen](docs/screen.svg)

## Install

On Windows, open **PowerShell** and run:

```powershell
irm https://raw.githubusercontent.com/Shriyans406/kicad-hsrules/main/install.ps1 | iex
```

From Command Prompt:

```bat
powershell -ExecutionPolicy Bypass -c "irm https://raw.githubusercontent.com/Shriyans406/kicad-hsrules/main/install.ps1 | iex"
```

You do not need Git or Python: the installer fetches [uv](https://docs.astral.sh/uv/), which brings what is needed. [KiCad](https://www.kicad.org/) 8 or newer is only required for `hsrules drc`. Run `hsrules doctor` to check the install.

## First steps

Go to your KiCad project folder and start the screen:

```powershell
cd "C:\path\to\your\project"
```

```powershell
hsrules
```

Move with the arrow keys or type a word, then press Enter. Ctrl-C goes back. Choose **Guide me**: it asks where you are and runs the right steps.

| You are | It does |
|---|---|
| Planning the wires | Writes the rules file, so KiCad warns you while you route |
| Routing | Checks what is drawn so far and explains each failure |
| Finished | Checks everything, saves a report, runs KiCad's own check and gives a verdict |

![hsrules scan](docs/scan.svg)

![hsrules guide explaining two failures](docs/guide.svg)

Save the board in KiCad before checking: hsrules reads the saved file.

## Name your nets so they are found

hsrules recognises fast signals by net name. Set the labels in the schematic, then press F8 in the PCB editor.

| Interface | The name contains | Pair endings | Example |
|---|---|---|---|
| `usb2` | `D+`, `D_P`, `_DP` or `USB_P` at the end | `_P`/`_N`, `_DP`/`_DM`, `D+`/`D-` | `USB_D_P`, `USB_D_N` |
| `usb3` | `USB3` with `TX` or `RX`, or `SSTX`, `SSRX` | `_P`/`_N`, `+`/`-` | `USB3_TX_P` |
| `ethernet` | `ETH`, `MDI` or `TRD0`, `TRD1`, ... | `_P`/`_N`, `+`/`-` | `ETH_TRD0_P` |
| `pcie` | `PCI` with `TX` or `RX` | `_P`/`_N`, `+`/`-` | `PCIE_RX_P` |
| `ddr3` | a DQS pair with its byte of data nets | `_P`/`_N`, `P`/`N`, `+`/`-` | `DQS0_P`, `DQ0` to `DQ7`, `DM0` |

If your names are different, tell it which nets to use: `--match "*DATA*"`.

## Commands

| Command | What it does |
|---|---|
| `hsrules guide` | Asks where you are and runs the right steps |
| `hsrules scan` | Shows fast signals, tracks and layer heights |
| `hsrules setup` | Saves your layer details in this folder |
| `hsrules rules board.kicad_pcb --for usb2` | Writes the rules file (`--force` replaces it) |
| `hsrules check board.kicad_pcb --for usb2` | Checks the drawn wires |
| `hsrules drc board.kicad_pcb` | Runs KiCad's own check |
| `hsrules lengths board.kicad_pcb` | Length and via count of each net |
| `hsrules width` | Trace width for an impedance |
| `hsrules ohms` | Impedance of a trace width |
| `hsrules interfaces usb2` | Each limit and where it came from |
| `hsrules doctor` | Checks the install and shows how to update |

`check` uses `usb2` unless you give `--for` or saved another with `setup`. Add `--report report.html` to save a web page. Add `--help` to any command for its options.

## What to trust, and what not

- Every limit is marked **unverified**: none has been compared with a primary source yet. Check yours against your chip maker's numbers.
- Trace widths come from textbook formulas. Confirm them with your board maker.
- `check` does not measure impedance, and the ground checks need filled ground zones (press B, then save).
- The `ddr3` limits are for DDR3, not DDR4 or later.
- A pass is not a sign-off.

## If something goes wrong

| You see | Do this |
|---|---|
| `hsrules` is not recognized | Open a new terminal |
| No fast signals recognised | Check the names against the table above |
| None has tracks yet | Draw the wires and save the board |
| A rules file already exists | Choose replace, or use `--force` |
| KiCad `NOT FOUND` | Install KiCad 8 or newer |

## Update and remove

To update, run the install command again. To remove hsrules:

```powershell
irm https://raw.githubusercontent.com/Shriyans406/kicad-hsrules/main/uninstall.ps1 | iex
```

Your boards, rules files and reports stay.

## Check a board on every push

Add this file to your board's repository as `.github/workflows/hsrules.yml`. The run fails when a limit is broken and keeps the report.

```yaml
name: hsrules
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: Shriyans406/kicad-hsrules@v1.0.0
        with:
          board: path/to/board.kicad_pcb
          interface: usb2
```

## Work on the code

```powershell
git clone https://github.com/Shriyans406/kicad-hsrules
```

```powershell
cd kicad-hsrules
```

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\pip install -e ".[dev]"
```

```powershell
.venv\Scripts\pytest
```

Python 3.11 or newer. The interface limits are YAML files in `src/hsrules/templates`, each with its sources.
