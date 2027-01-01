# ipc-pretty

Makes KiCad footprints from datasheet dimensions, using the IPC-7351B equations for surface-mount parts and the IPC-2222 and IPC-2221 rules for through-hole parts.

![The ipc-pretty window](docs/window.png)

Supports:

- QFN, DFN, SOIC, SSOP, TSSOP, QFP, SOJ, PLCC and BGA
- SOT-23, SOT-563, SOT-223, SOT-89, DPAK and PowerPAK
- chip parts, LEDs, diodes (SMA, SMB, SOD-123, SOD-123F) and MELF
- tantalum and aluminum electrolytic capacitors
- crystals and oscillators
- through-hole: DIP, SIP, pin headers and sockets, axial and radial parts, TO-220, TO-247, TO-92, round metal TO, PGA and mounting holes
- RF, beta: SMA connectors (edge and through-hole), shield can frames and ground via fences. IPC-7351 has no rules for these, so check them against the maker's drawing.

The footprints work in KiCad 8, 9, 10 and 11.

## Use it

Download `ipc-pretty-window.zip` from the [releases page](https://github.com/2AB5/ipc-pretty/releases), unzip it and double-click `ipc-pretty.pyw`.
You need Python 3.9 or newer (on Linux also `python3-tk`).

1. Pick a package and type the dimensions from the datasheet.
2. Check the preview and the warnings.
3. Save into a `.pretty` folder, and add that folder in KiCad under Preferences > Manage Footprint Libraries.

Keep **Save a 3D model too** ticked to get a simple STEP model with the same dimensions. It goes into a `.3dshapes` folder next to the library.

## Density levels

There are three pad sizes. Choose one under **Density**, or tick the box to save all three.

| | Pads | Use it for |
|---|---|---|
| **M** (most) | largest | roomy boards, hand soldering, rough use |
| **N** (nominal) | medium | most boards; this is the default |
| **L** (least) | smallest | small, crowded boards |

## Check a footprint

Got a footprint from somewhere else? Type the package dimensions, press **Check a footprint...** and pick its `.kicad_mod` file.
It is drawn over the calculated pads, and the pads outside the Least to Most range are listed.

## Command line

    python -m ipc_pretty qfn --body 2.9:3.1 --pins 4x4 --pitch 0.5 --lead-len 0.3:0.5 --lead-width 0.18:0.30 --ep 1.7 --out my.pretty

Dimensions are min:max in mm. `python -m ipc_pretty --help` lists the packages, and `--check file.kicad_mod` checks a file instead of saving one.

## KiCad 11 wizard

Download `ipc-pretty-pcm.zip` from the [releases page](https://github.com/2AB5/ipc-pretty/releases) and don't unzip it.
In KiCad, open the Plugin and Content Manager, click Install from File and pick the zip.
Then turn on the KiCad API in Preferences > Plugins and restart.
Click the ipc-pretty button in the Footprint Editor toolbar, or use File > Create Footprint. With the PCB Editor open, only the menu works.
The 3D model is stored inside the footprint.
Tested on 11.0.0-rc1 on Windows and Linux.

## Accuracy

The pads were compared with KiCad's own library and with drawings from TI, ADI, MACOM, KEMET, Vishay, Panasonic and Diodes Inc. See [docs/NOTES.md](docs/NOTES.md).
Check every footprint against the datasheet before you order boards.

## Licence

[MIT](LICENSE)
