"""Solder fillet goals per lead style and density level (IPC-7351B values)."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Density(Enum):
    MOST = "M"      # level A: largest pads
    NOMINAL = "N"
    LEAST = "L"     # level C: smallest pads


@dataclass(frozen=True)
class Goals:
    toe: float
    heel: float
    side: float
    courtyard: float
    grid: float = 0.05


def _row(m, n, l, grid=0.05):
    return {d: Goals(*v, grid=grid) for d, v in zip(Density, (m, n, l))}


#                 toe   heel  side  courtyard
TABLE = {
    "gullwing": _row((0.55, 0.45, 0.05, 0.50),
                     (0.35, 0.35, 0.03, 0.25),
                     (0.15, 0.25, 0.01, 0.10)),
    "gullwing_fine": _row((0.55, 0.45, 0.01, 0.50),
                          (0.35, 0.35, -0.02, 0.25),
                          (0.15, 0.25, -0.04, 0.10)),
    # The bend, which IPC calls the heel, is on the outside here too, so its goal is in the toe column.
    "jlead": _row((0.55, 0.10, 0.05, 0.50),
                  (0.35, 0.00, 0.03, 0.25),
                  (0.15, -0.10, 0.01, 0.10)),
    "nolead": _row((0.40, 0.00, -0.04, 0.50),
                   (0.30, 0.00, -0.04, 0.25),
                   (0.20, 0.00, -0.04, 0.10)),
    # Terminals set back from the body edge: no side wall to wet, so hardly any fillet.
    "nolead_setback": _row((0.05, 0.05, 0.05, 0.50),
                           (0.00, 0.00, 0.00, 0.25),
                           (-0.05, -0.05, -0.05, 0.10)),
    "chip": _row((0.55, 0.00, 0.05, 0.50),
                 (0.35, 0.00, 0.00, 0.25),
                 (0.15, 0.00, -0.05, 0.10)),
    # Leads bent in under a molded body: SMA, SMB and SMC diodes, tantalum capacitors. The bend, which
    # IPC calls the heel, is on the outside here, so IPC's heel goal is in the toe column.
    "molded": _row((0.80, 0.25, 0.01, 0.50),
                   (0.50, 0.15, -0.05, 0.25),
                   (0.20, 0.07, -0.10, 0.10)),
    "melf": _row((0.60, 0.20, 0.10, 0.50),
                 (0.40, 0.10, 0.05, 0.25),
                 (0.20, 0.02, 0.01, 0.10)),
    # Aluminum electrolytic capacitors and crystals in a metal can, up to 10 mm high and higher.
    "can": _row((0.70, 0.00, 0.50, 1.00),
                (0.50, -0.10, 0.40, 0.50),
                (0.30, -0.20, 0.30, 0.25)),
    "can_tall": _row((1.00, 0.00, 0.60, 1.00),
                     (0.70, -0.05, 0.50, 0.50),
                     (0.40, -0.10, 0.40, 0.25)),
    "flat": _row((0.30, 0.00, 0.05, 0.20),
                 (0.20, 0.00, 0.00, 0.15),
                 (0.10, 0.00, -0.05, 0.10)),
    # Terminals under the corners: the toe goal counts on both outer edges, the heel goal on both inner ones.
    "corner": _row((0.35, 0.10, 0.00, 0.50),
                   (0.25, 0.00, 0.00, 0.25),
                   (0.15, -0.05, 0.00, 0.10)),
    "chip_small": _row((0.30, 0.00, 0.05, 0.20),
                       (0.20, 0.00, 0.00, 0.15),
                       (0.10, 0.00, -0.05, 0.10), grid=0.02),
}

# Through-hole: added to the largest lead for the hole (IPC-2222), and to the hole for the pad (IPC-2221, twice
# the 0.05 mm ring plus the fabrication allowance). Levels A, B and C.
HOLES = {Density.MOST: (0.25, 0.70), Density.NOMINAL: (0.20, 0.60), Density.LEAST: (0.15, 0.50)}
HOLE_COURTYARD = {Density.MOST: 0.50, Density.NOMINAL: 0.25, Density.LEAST: 0.10}

BGA_COURTYARD = {Density.MOST: 2.00, Density.NOMINAL: 1.00, Density.LEAST: 0.50}
# Land for a collapsing ball, both in mm.
BALL_LANDS = ((0.75, 0.55), (0.65, 0.50), (0.60, 0.45), (0.55, 0.40), (0.50, 0.40), (0.45, 0.35), (0.40, 0.30),
              (0.35, 0.30), (0.30, 0.25), (0.25, 0.20), (0.20, 0.17), (0.17, 0.15), (0.15, 0.13))

FINE_PITCH = 0.625
SMALL_CHIP_LENGTH = 1.6
TALL_CAN = 10.0


def goals_for(style: str, density: Density = Density.NOMINAL) -> Goals:
    return TABLE[style][Density(density)]
