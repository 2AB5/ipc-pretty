# Notes

## Choices made here

- Fab tolerance 0.10 mm and placement 0.05 mm by default (`Process`), same as KiCad's defaults.
- Z, G and X are each rounded to the nearest 0.05 mm (0.02 mm for chips under 1608/0603).
- Perimeter pads keep 0.20 mm to an exposed pad by trimming the heel. The toe never moves.
- Courtyard uses the maximum body. KiCad's library uses the nominal body, so ours can be larger.
- Pads closer than 0.15 mm raise a warning; nothing is changed silently.
- Where adjacent rows come within 0.15 mm at a corner, the end pads lose some heel. KiCad cuts a
  chamfer instead, or leaves the smaller gap.
- Exposed pad paste: 65% coverage, split into windows of up to 1.3 mm of pad each.
- Thermal vias: 0.3 mm drill and 0.6 mm copper by default, spread evenly. A new KiCad board
  rejects smaller holes until its minimum is lowered. They carry the exposed pad's
  number, and a copper area of the same size is added on the back. Vias under paste should be filled or
  plugged, so those give a warning.
- Silkscreen stays 0.20 mm from copper. The pin 1 arrow can stick out of the courtyard on tight parts.
- The window works in mm, mil or inch. Footprint names and files stay in mm, as in KiCad.
- The window can change these clearances, and can take the maker's recommended pads. Those are used as
  given: tight gaps raise a warning, nothing is trimmed.
- Diodes, LEDs and tantalum capacitors get a silkscreen bracket around pad 1 and a bevelled corner on the
  fab layer, as in KiCad's library. Pad 1 is the cathode, or the positive end of a capacitor.
- Leads bent in under the body (SMA, tantalum) have IPC's heel on the outside. The tantalum pads match the
  land table in KEMET's T491 datasheet at all three densities.
- SOT-223, DPAK and D2PAK: leads and tab both use the gullwing goals. The origin is halfway between the lead
  tips and the end of the tab. KiCad puts it at the centre of the body on DPAK and D2PAK.
- SOT-89: the middle lead runs on into the tab, so its pad reaches the tab pad.
- PowerPAK and similar parts use the no-lead goals for the leads and the tab. The fingers at the drain end are not
  drawn separately; the tab pad is one rectangle.
- Flat leads (SOD-123F, SOT-563) have no heel goal, so the pads are shorter than for gullwing leads. At 0.5 mm pitch
  density M leaves only 0.05 mm between pads, which gives a warning.
- Electrolytic capacitors: IPC has larger goals for parts above 10 mm, so the height changes the pads.
- Crystals and oscillators: the pads reach past the terminals on both outer edges. Pad 1 is at the bottom left, as in
  the makers' top views and in KiCad's library. Oscillators with 6 pads fit under DFN.
- The goals for MELF, cans, flat leads and corner terminals were checked against [QEDA](https://github.com/qeda/qeda).
- J-leads (SOJ, PLCC) have the bend, and so IPC's heel, on the outside. The lead length runs from there to the
  lead tip. Most datasheets give the contact spacing instead; the lead span minus that spacing is close.
- Checking a footprint: a pad is fine when its outer edge, inner edge and width are between Least and Most,
  with 0.05 mm to spare for rounding. Only pads are compared, not silkscreen, paste or courtyard.
- BGA: lands follow the IPC-7351B table for collapsing balls, so all three densities have the same pads and
  differ in courtyard only.
- 3D models use the nominal dimensions and the maximum height. Without a height they get a typical one. Metal
  thickness, body slope and colours are not in the form, so they are typical values too.
- The footprint points to its model by the full path, so moving the folder breaks the link. When the library is
  in the folder of a KiCad project, the path starts at the project instead and can move with it.
- The KiCad 11 wizard puts the STEP model inside the footprint file, so there is no separate file to lose. It is
  stored uncompressed before Python 3.14, so a footprint with many leads can reach 700 kB. Turn off **3D model** to
  leave it out.
- M and L footprints get `_M` or `_L` on the name.

## Density levels

M, N and L (levels A, B and C in IPC-7351B) set how far a pad reaches past the lead, and the courtyard. For
gullwing leads with more than 0.625 mm pitch, in mm:

| | Toe | Heel | Side | Courtyard |
|---|---|---|---|---|
| M, most | 0.55 | 0.45 | 0.05 | 0.50 |
| N, nominal | 0.35 | 0.35 | 0.03 | 0.25 |
| L, least | 0.15 | 0.25 | 0.01 | 0.10 |

The other lead types have their own rows in `ipc_pretty/goals.py`. In the window it is the Density list under the
dimensions, and on the command line `--density M`.

## Comparison with KiCad's library

    git clone --depth 1 https://github.com/pointhi/kicad-footprint-generator
    git clone --depth 1 https://github.com/KiCad/kicad-footprints
    git clone --depth 1 -b 5.1.6 https://github.com/KiCad/kicad-footprints kicad-footprints-5.1.6
    pip install pyyaml
    python tools/compare_footprints.py kicad-footprint-generator kicad-footprints kicad-footprints-5.1.6 out

Uses the input dimensions of KiCad's generator and compares every pad with the published footprint.
373 are identical and 24 differ; `results/footprints.txt` lists them. Chips are compared with 5.1.6, because
the chip library was later rebuilt from other dimensions.

The pad sizes listed for KiCad in `results/` come from KiCad's footprint library (CC BY-SA 4.0).

## Common packages

    python tools/common_packages.py <kicad footprints folder>

compares 101 common packages, built from JEDEC limits, with KiCad's library; the output is in
`results/common.txt`. Loose lead tolerances give long pads: SC-70 is 0.2 mm longer at the heel than
KiCad's, which starts from a tighter drawing. The crystals use typical terminal sizes, because these differ from
maker to maker.

## A whole board

    python tools/example_board.py <KiCad demos>/kit-dev-coldfire-xilinx_5213 out

swaps the footprints on KiCad's ColdFire demo board for ours, 109 of 160, and compares the pads; the output is in
`results/example_board.txt`. All are within IPC-7351B except the 1206 LEDs, whose pads in KiCad reach 0.15 mm
further in than ours at density M. Design rule check in KiCad 10 and 11, with refilled zones:

| Board | Clearance | Shorts | Unconnected |
|---|---|---|---|
| Original | 0 | 0 | 0 |
| N | 2 | 0 | 0 |
| L | 1 | 0 | 0 |
| M | 24 | 1 | 0 |

At N and L they are all at U101, a SOT-353 with a track close to its pads. M needs more room than this board was routed
for. KiCad also notes that the swapped parts differ from its library.

On StickHub, a very dense demo, even L does not fit: its chip pads are smaller than IPC-7351B Least.

## KiCad 8, 9 and 10

699 generated footprints load in 8.0.9, 9.0.9 and 10.0.9 with every pad unchanged. The design rule check
is clean for 696 of them at 0.09 mm clearance; the other 3 have vias too close together, which the tool
warns about. With KiCad's default 0.2 mm clearance, fine-pitch parts are reported.

## Real parts

    python tools/compare_vendor.py

compares 34 TI, ADI, MACOM, Vishay, Panasonic and Diodes Inc. packages with the makers' own land patterns; the output is
in `results/vendor.txt`. No-lead makers print shorter toes than IPC nominal, so `--density L` is the
closest match there. On SOIC the heel is much longer than TI's, because IPC allows for the whole
0.4 to 1.27 mm lead length range.

SOT-223 and DPAK agree with TI within 0.05 mm at the outer edges and in width. TI's SOT-89 and PLCC pads
are larger than ours, by 0.55 and 0.20 mm over the outer edges.

Vishay's MELF pads agree within 0.10 mm in gap and width; for the two smaller sizes the outer edges match density L.
Panasonic's pads for a 6.3 mm capacitor have our width but are 0.6 mm shorter over the outer edges.

For set-back terminals, IPC gives pads that stay near the terminal. MACOM's MAAM-011324 datasheet
draws pads about 0.45 mm longer at each end, so follow the datasheet if you need that part's RF layout.

## Not covered yet

SOT-specific rules, non-collapsing balls.
KiCad's library is nominal density, so M and L are checked by hand calculation and, for tantalum, with KEMET.
