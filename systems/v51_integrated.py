"""Incremental V5.1 turn-based device subsystem for Fallen Angel.

Pure Python, deterministic when supplied a seed. This module provides real state,
turn progression and explicit challenge APIs; art/UI hookups remain partial and
are documented honestly in the V5.1 changelog.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
import random

@dataclass
class Challenge:
    progress: int = 0
    target: int = 3
    instability: int = 0
    active: bool = False
    complete: bool = False

    def advance(self, correct: bool = True) -> bool:
        if self.complete: return True
        self.active = True
        if correct:
            self.progress += 1
            self.instability = max(0, self.instability - 1)
        else:
            self.instability = min(100, self.instability + 12)
            self.progress = max(0, self.progress - 1)
        if self.progress >= self.target:
            self.complete, self.active = True, False
        return self.complete

@dataclass
class Tether:
    anchor_x: float
    anchor_y: float
    max_distance: float
    tension: float = 0.0

    def update(self, x: float, y: float) -> float:
        dx, dy = x-self.anchor_x, y-self.anchor_y
        dist = (dx*dx + dy*dy) ** 0.5
        self.tension = max(0.0, min(100.0, (dist-self.max_distance) * 10.0))
        return self.tension

class V51DeviceState:
    DEVICE_NAMES = ("circlet", "harness", "lattice", "plates", "tether", "belt")
    OVERRIDES = ("invert", "suppress", "interrupt", "interference", "surge", "delay")
    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)
        self.challenges = {name: Challenge() for name in self.DEVICE_NAMES}
        self.feather_stage = 0  # 0..5
        self.feather_shed_turns = 0
        self.halo_stability = 100
        self.override_cooldown = 0
        self.override_history: list[str] = []
        self.override_active: str | None = None
        self.override_turns = 0
        self.override_probability = 0.08
        self.tethers: list[Tether] = []
        self.plate_balance = 0.0
        self.calibration = [0, 0, 0]
        self.core_interference = 0

    def turn_start(self, tail_mass: int = 1) -> dict:
        if self.override_cooldown: self.override_cooldown -= 1
        if self.override_active:
            self.override_turns -= 1
            if self.override_turns <= 0: self.override_active = None
        if self.feather_shed_turns: self.feather_shed_turns -= 1
        if not self.feather_shed_turns: self.feather_stage = min(5, self.feather_stage + 1)
        # The halo RNG is bounded and restores control automatically.
        if not self.override_active and not self.override_cooldown and self.rng.random() < self.override_probability:
            self.override_active = self.rng.choice(self.OVERRIDES)
            self.override_turns = 1
            self.override_cooldown = 3
            self.halo_stability = max(0, self.halo_stability - 8)
            self.override_history.append(self.override_active)
            self.override_history = self.override_history[-8:]
        self.core_interference = min(100, self.core_interference + (2 if self.override_active == "surge" else 0))
        return self.view(tail_mass)

    def shed_feathers(self, success: bool) -> bool:
        if success:
            self.feather_stage = max(0, self.feather_stage - 2)
            self.feather_shed_turns = 2
            return True
        self.feather_stage = min(5, self.feather_stage + 1)
        return False

    def balance(self, position: float, weight: float) -> float:
        self.plate_balance = max(-100.0, min(100.0, position * weight))
        return self.plate_balance

    def calibrate(self, module: int, value: int, expected: int) -> bool:
        if module not in (0,1,2): raise IndexError("calibration module must be 0, 1, or 2")
        if value == expected:
            self.calibration[module] = min(3, self.calibration[module] + 1)
            self.challenges["belt"].advance(True)
            return True
        self.challenges["belt"].advance(False)
        return False

    def lattice_step(self, correct: bool) -> bool: return self.challenges["lattice"].advance(correct)
    def circlet_step(self, correct: bool) -> bool: return self.challenges["circlet"].advance(correct)
    def harness_step(self, correct: bool) -> bool: return self.challenges["harness"].advance(correct)
    def plates_step(self, correct: bool) -> bool: return self.challenges["plates"].advance(correct)

    def tether_update(self, x: float, y: float) -> list[float]:
        return [t.update(x,y) for t in self.tethers]

    def view(self, tail_mass: int = 1) -> dict:
        return {"feather_stage": self.feather_stage, "halo_stability": self.halo_stability,
                "override": self.override_active, "override_turns": self.override_turns,
                "override_cooldown": self.override_cooldown, "override_history": list(self.override_history),
                "plate_balance": self.plate_balance, "calibration": list(self.calibration),
                "core_interference": self.core_interference, "tail_mass": int(tail_mass),
                "tether_tension": [t.tension for t in self.tethers],
                "devices": {k: asdict(v) for k,v in self.challenges.items()}}
