"""A toleranced datasheet dimension, in millimetres."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Dim:
    min: float
    max: float
    nom: float | None = None

    def __post_init__(self):
        if not (math.isfinite(self.min) and math.isfinite(self.max)):
            raise ValueError("dimension limits must be finite numbers")
        if self.min > self.max:
            raise ValueError(f"min {self.min} is larger than max {self.max}")
        if self.nom is None:
            object.__setattr__(self, "nom", (self.min + self.max) / 2)
        elif not self.min - 1e-9 <= self.nom <= self.max + 1e-9:
            raise ValueError(f"nominal {self.nom} is outside {self.min}..{self.max}")

    @classmethod
    def exact(cls, value: float) -> "Dim":
        return cls(value, value, value)

    @classmethod
    def pm(cls, nom: float, tol: float) -> "Dim":
        return cls(nom - tol, nom + tol, nom)

    @property
    def tol(self) -> float:
        """Total tolerance band (max - min)."""
        return self.max - self.min
