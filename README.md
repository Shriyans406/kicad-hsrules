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
