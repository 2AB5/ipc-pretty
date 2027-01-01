"""ipc_pretty - IPC-7351B land patterns and KiCad footprints, standard library only, no KiCad needed."""
from .dims import Dim
from .goals import Density, Goals, goals_for
from .solver import Land, Process, solve
from .families import MakerPads, Pattern, Rules, chip, ball_grid, corner_pads, gullwing, nolead, tabbed, two_lead
from .footprint import (Footprint, Vias, bga, can_part, chip_part, crystal, melf_part, molded_part, plcc, qfn, qfp,
                        soic, soj, tab_part)
from .kicad_mod import dumps, save
from .check import Match, compare, read_pads

__all__ = ["Dim", "Density", "Goals", "goals_for", "Land", "Process", "solve",
           "MakerPads", "Pattern", "Rules", "chip", "ball_grid", "corner_pads", "gullwing", "nolead", "tabbed", "two_lead",
           "Footprint", "Vias", "bga", "can_part", "chip_part", "crystal", "melf_part", "molded_part", "plcc", "qfn",
           "qfp", "soic", "soj", "tab_part",
           "Match", "compare", "read_pads", "dumps", "save"]
