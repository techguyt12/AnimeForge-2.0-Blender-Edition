"""Small deterministic 2D solver for authored animation (units: canvas pixels, seconds).

A fixed step keeps preview and export independent of display refresh rate. Bodies
are circles with a per-body floor offset. This is a stylized character-root solver,
not a full articulated-body dynamics or real-world engineering simulation.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

STEP = 1 / 120


def number(value: Any, name: str, lo: float, hi: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    value = float(value)
    if not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError(f"{name} must be finite and between {lo:g} and {hi:g}")
    return value


@dataclass(frozen=True)
class PhysicsSettings:
    mode: str = "realistic"
    gravity: float = 900.0
    friction: float = 7.0
    restitution: float = .12
    stiffness: float = 22.0
    damping: float = 7.0
    wind: float = 0.0
    exaggeration: float = 1.0
    yaw: float = 0.0
    secondary: bool = True

    @classmethod
    def from_dict(cls, raw: dict | None = None) -> "PhysicsSettings":
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            raise ValueError("physics must be an object")
        mode = raw.get("mode", "realistic")
        if mode not in ("realistic", "anime", "custom"):
            raise ValueError("mode must be realistic, anime or custom")
        defaults = cls(mode=mode) if mode != "anime" else cls(
            mode=mode, gravity=640, restitution=.25, stiffness=26,
            damping=5, wind=35, exaggeration=1.35)
        limits = dict(gravity=(0, 2500), friction=(0, 30), restitution=(0, 1),
                      stiffness=(1, 80), damping=(0, 30), wind=(-600, 600),
                      exaggeration=(.5, 2), yaw=(-80, 80))
        values = {k: number(raw.get(k, getattr(defaults, k)), k, *bounds)
                  for k, bounds in limits.items()}
        secondary = raw.get("secondary", defaults.secondary)
        if not isinstance(secondary, bool):
            raise ValueError("secondary must be a boolean")
        return cls(mode=mode, secondary=secondary, **values)


@dataclass
class Body:
    x: float
    y: float
    ground: float
    radius: float = 14.0
    mass: float = 1.0
    vx: float = 0.0
    vy: float = 0.0
    grounded: bool = True

    def impulse(self, ix: float, iy: float) -> None:
        self.vx += ix / self.mass
        self.vy += iy / self.mass
        if iy < 0:
            self.grounded = False


class World:
    def __init__(self, width: float, settings: PhysicsSettings):
        self.width = number(width, "world width", 100, 4096)
        self.settings = settings
        self.bodies: list[Body] = []

    def add(self, body: Body) -> Body:
        if len(self.bodies) >= 16:
            raise ValueError("At most 16 simulation bodies are supported")
        for field, bounds in {"x":(-10000,10000),"y":(-10000,10000),
                              "ground":(-10000,10000),"mass":(.01,1000),
                              "radius":(1,self.width/4),"vx":(-10000,10000),
                              "vy":(-10000,10000)}.items():
            number(getattr(body, field), field, *bounds)
        self.bodies.append(body)
        self._bounds(body)
        return body

    def _bounds(self, b: Body) -> None:
        e = self.settings.restitution
        if b.x < b.radius:
            b.x = b.radius
            b.vx = max(0, -b.vx * e)
        elif b.x > self.width - b.radius:
            b.x = self.width - b.radius
            b.vx = min(0, -b.vx * e)
        if b.y >= b.ground:
            b.y = b.ground
            b.vy = -b.vy * e if b.vy > 50 else min(b.vy, 0.0)
            b.grounded = b.vy >= -1e-6
        else:
            b.grounded = False

    def step(self, targets: list[float | None] | None = None) -> None:
        s = self.settings
        if targets is None:
            targets = [None] * len(self.bodies)
        if len(targets) != len(self.bodies):
            raise ValueError("Each body needs one target or None")
        for b, target in zip(self.bodies, targets):
            # A bounded proportional/derivative motor follows authored root
            # trajectories. Momentum still matters, especially near contacts.
            if target is not None:
                target = number(target, "root target", -10000, 10000)
                accel = max(-5000, min(5000, (target-b.x)*s.stiffness - b.vx*s.damping))
                b.vx += accel*STEP
            if b.grounded:
                # Ground drag also affects motor-driven bodies; custom friction
                # must have a visible effect on authored movement.
                b.vx *= math.exp(-s.friction * STEP * (.25 if target is not None else 1.))
            b.vy += s.gravity * STEP
            b.x += b.vx * STEP
            b.y += b.vy * STEP
            self._bounds(b)
        # Multiple deterministic passes correct overlapping root circles.
        for _ in range(6):
            for i, a in enumerate(self.bodies):
                for b in self.bodies[i+1:]:
                    dx, dy = b.x-a.x, b.y-a.y
                    d = math.hypot(dx, dy)
                    penetration = a.radius+b.radius-d
                    if penetration <= 0:
                        continue
                    nx, ny = (dx/d, dy/d) if d > 1e-8 else (1., 0.)
                    wa, wb = 1/a.mass, 1/b.mass
                    total = wa+wb
                    a.x -= nx*penetration*wa/total
                    a.y -= ny*penetration*wa/total
                    b.x += nx*penetration*wb/total
                    b.y += ny*penetration*wb/total
                    speed = (b.vx-a.vx)*nx+(b.vy-a.vy)*ny
                    if speed < 0:
                        impulse = -(1+s.restitution)*speed/total
                        a.vx -= impulse*wa*nx
                        a.vy -= impulse*wa*ny
                        b.vx += impulse*wb*nx
                        b.vy += impulse*wb*ny
            for b in self.bodies:
                self._bounds(b)


class SpringChain:
    """Lightweight Verlet/PBD chain for scarves, hair and flexible hems."""
    def __init__(self, anchor: tuple[float, float], segments: int = 4, length: float = 11):
        if not 1 <= segments <= 12:
            raise ValueError("secondary chain must have 1–12 segments")
        self.length = number(length, "segment length", 1, 100)
        self.points = [(anchor[0], anchor[1]+i*length) for i in range(segments+1)]
        self.previous = self.points[:]

    def step(self, anchor: tuple[float,float], settings: PhysicsSettings,
             floor: float, gust: float = 0.0) -> list[tuple[float,float]]:
        drag = math.exp(-settings.damping*STEP*.6)
        for i in range(1,len(self.points)):
            x,y = self.points[i]
            px,py = self.previous[i]
            self.previous[i] = (x,y)
            self.points[i] = (x+(x-px)*drag+(settings.wind+gust)*STEP*STEP,
                              y+(y-py)*drag+settings.gravity*.65*STEP*STEP)
        for _ in range(6):
            self.points[0] = anchor
            for i in range(1,len(self.points)):
                ax,ay = self.points[i-1]
                bx,by = self.points[i]
                dx,dy = bx-ax, by-ay
                d = math.hypot(dx,dy)
                if d < 1e-8:
                    dx,dy,d = 0.,1.,1.
                correction = (d-self.length)/d
                weight = 1. if i==1 else .5
                self.points[i] = (bx-dx*correction*weight, min(floor,by-dy*correction*weight))
                if i>1:
                    self.points[i-1] = (ax+dx*correction*.5,min(floor,ay+dy*correction*.5))
        return self.points[:]
