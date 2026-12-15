"""Approximate trace impedance from closed-form formulas.

Textbook approximations: Hammerstad and Jensen for microstrip, Cohn for
stripline, and the common edge-coupling factors for pairs. They are good for
a first width, not for sign-off: confirm with your board house's calculator.
All lengths are in millimetres.
"""
import math

ETA0 = 376.730313  # impedance of free space, ohms


class ImpedanceError(ValueError):
    """The inputs are outside what the formulas can handle."""


def _check(er: float, h: float, t: float) -> None:
    if not 1 <= er <= 15:
        raise ImpedanceError("er must be between 1 and 15")
    if h <= 0:
        raise ImpedanceError("h must be greater than 0")
    if t < 0 or t >= h:
        raise ImpedanceError("t must be 0 or more and smaller than h")


def microstrip_z0(w: float, h: float, er: float, t: float = 0.035) -> float:
    """Single trace on an outer layer, one reference plane at distance h."""
    _check(er, h, t)
    if w <= 0:
        raise ImpedanceError("w must be greater than 0")
    if t > 0:
        w = w + (t / math.pi) * (1 + math.log(2 * h / t))
    u = w / h
    er_eff = (er + 1) / 2 + (er - 1) / 2 * (1 + 12 / u) ** -0.5
    if u < 1:
        er_eff += (er - 1) / 2 * 0.04 * (1 - u) ** 2
        return 60 / math.sqrt(er_eff) * math.log(8 / u + u / 4)
    return ETA0 / (math.sqrt(er_eff) * (u + 1.393 + 0.667 * math.log(u + 1.444)))


def microstrip_zdiff(w: float, s: float, h: float, er: float, t: float = 0.035) -> float:
    """Edge-coupled pair on an outer layer. s is the gap between the two traces."""
    if s <= 0:
        raise ImpedanceError("s must be greater than 0")
    z0 = microstrip_z0(w, h, er, t)
    return 2 * z0 * (1 - 0.48 * math.exp(-0.96 * s / h))


def _elliptic_k(k: float) -> float:
    """Complete elliptic integral of the first kind, by the arithmetic-geometric mean."""
    a, b = 1.0, math.sqrt(1 - k * k)
    for _ in range(40):
        a, b = (a + b) / 2, math.sqrt(a * b)
    return math.pi / (2 * a)


def stripline_z0(w: float, b: float, er: float, t: float = 0.035) -> float:
    """Single trace centred between two planes that are b apart."""
    _check(er, b, t)
    if w <= 0:
        raise ImpedanceError("w must be greater than 0")
    if t > 0:
        w = w + (t / math.pi) * (1 + math.log(2 * b / t))
    x = math.pi * w / (2 * b)
    k = 1 / math.cosh(x)
    k_other = math.tanh(x)
    return 30 * math.pi / math.sqrt(er) * _elliptic_k(k) / _elliptic_k(k_other)


def stripline_zdiff(w: float, s: float, b: float, er: float, t: float = 0.035) -> float:
    """Edge-coupled pair centred between two planes that are b apart."""
    if s <= 0:
        raise ImpedanceError("s must be greater than 0")
    z0 = stripline_z0(w, b, er, t)
    return 2 * z0 * (1 - 0.347 * math.exp(-2.9 * s / b))


def impedance(structure: str, mode: str, w: float, h: float, er: float,
              t: float = 0.035, s: float | None = None) -> float:
    """Impedance in ohms. h is the plane distance (microstrip) or plane-to-plane distance (stripline)."""
    if structure not in ("microstrip", "stripline"):
        raise ImpedanceError("structure must be microstrip or stripline")
    if mode == "single_ended":
        return microstrip_z0(w, h, er, t) if structure == "microstrip" else stripline_z0(w, h, er, t)
    if mode == "differential":
        if s is None:
            raise ImpedanceError("a differential pair needs the gap between the traces (--gap)")
        if structure == "microstrip":
            return microstrip_zdiff(w, s, h, er, t)
        return stripline_zdiff(w, s, h, er, t)
    raise ImpedanceError("mode must be single_ended or differential")


def width_for_impedance(structure: str, mode: str, target: float, h: float, er: float,
                        t: float = 0.035, s: float | None = None) -> float:
    """Trace width in mm that gives the target impedance (bisection search)."""
    if target <= 0:
        raise ImpedanceError("target must be greater than 0")
    lo, hi = 0.01, 20.0 * h
    z_lo = impedance(structure, mode, lo, h, er, t, s)
    z_hi = impedance(structure, mode, hi, h, er, t, s)
    if not z_hi <= target <= z_lo:
        raise ImpedanceError(
            f"no width between {lo:g} and {hi:g} mm gives {target:g} ohm with this stack-up "
            f"(range is {z_hi:.1f} to {z_lo:.1f} ohm)")
    for _ in range(80):
        mid = (lo + hi) / 2
        if impedance(structure, mode, mid, h, er, t, s) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2