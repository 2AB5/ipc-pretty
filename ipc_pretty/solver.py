"""The IPC-7351B land equations for one pair of opposing terminals.

    L  overall span across the terminals      Z  outer edge to outer edge of lands
    S  gap between the terminals              G  inner edge to inner edge of lands
    W  terminal width                         X  land width

    Zmax = Lmin + 2*toe  + sqrt(CL^2 + F^2 + P^2)
    Gmin = Smax - 2*heel - sqrt(CS^2 + F^2 + P^2)
    Xmax = Wmin + 2*side + sqrt(CW^2 + F^2 + P^2)
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .dims import Dim
from .goals import Goals


@dataclass(frozen=True)
class Process:
    fab: float = 0.10    # F, board fabrication tolerance
    place: float = 0.05  # P, placement tolerance


@dataclass(frozen=True)
class Land:
    Z: float
    G: float
    X: float

    @property
    def length(self) -> float:
        return (self.Z - self.G) / 2

    @property
    def center(self) -> float:
        return (self.Z + self.G) / 4

    def rounded(self, grid: float) -> "Land":
        return Land(*(snap(v, grid) for v in (self.Z, self.G, self.X)))


def snap(value: float, grid: float) -> float:
    """Round half away from zero. The epsilon hides binary float noise."""
    if grid <= 0:
        return value
    n = math.floor(abs(value) / grid + 0.5 + 1e-7)
    return round(math.copysign(n * grid, value), 6)


def gap_from_lead_length(span: Dim, lead: Dim) -> Dim:
    """Terminal gap S when the datasheet gives span L and lead length T.

    Worst case, S = L - 2T stacks three tolerances. IPC treats them as independent, so
    the band is their root sum square, centred on the worst-case band.
    """
    lo, hi = span.min - 2 * lead.max, span.max - 2 * lead.min
    mid, half = (lo + hi) / 2, math.sqrt(span.tol**2 + 2 * lead.tol**2) / 2
    return Dim(mid - half, mid + half)


def solve(span: Dim, gap: Dim, width: Dim, goals: Goals, process: Process = Process()) -> Land:
    def rss(c: float) -> float:
        return math.sqrt(c * c + process.fab**2 + process.place**2)

    land = Land(Z=span.min + 2 * goals.toe + rss(span.tol),
                G=gap.max - 2 * goals.heel - rss(gap.tol),
                X=width.min + 2 * goals.side + rss(width.tol))
    if land.Z <= land.G or land.X <= 0:
        raise ValueError("these dimensions give a pad with no area; check the inputs")
    return land
