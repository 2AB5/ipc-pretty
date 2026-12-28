"""ipc_pretty - IPC-7351B land patterns and KiCad footprints, standard library only, no KiCad needed."""
from .dims import Dim
from .goals import Density, Goals, goals_for
from .solver import Land, Process, solve
from .families import MakerPads, Pattern, Rules, chip, gullwing, nolead, two_lead
from .footprint import Footprint, Vias, chip_part, molded_part, qfn, qfp, soic
from .kicad_mod import dumps, save

__all__ = ["Dim", "Density", "Goals", "goals_for", "Land", "Process", "solve",
           "MakerPads", "Pattern", "Rules", "chip", "gullwing", "nolead", "two_lead",
           "Footprint", "Vias", "chip_part", "molded_part", "qfn", "qfp", "soic", "dumps", "save"]
