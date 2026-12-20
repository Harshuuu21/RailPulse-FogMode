"""Platform transfer time (SPEC §7). Pure.

A lightweight estimate, not a station digital twin: a station default (or a stored profile),
adjusted for same/different/unknown platforms, the passenger's own walking time and a preset
(luggage, elderly, wheelchair, children). Returns a central value and a range, with where every
number came from. Simulated station data is never presented as verified infrastructure data.
"""
from __future__ import annotations

from dataclasses import dataclass

from .fog_config import DEFAULT, FogConfig


@dataclass(frozen=True)
class StationProfile:
    station_code: str
    transfer_min: float                 # typical change between different platforms
    lo_min: float
    hi_min: float
    source: str = "default"             # default | simulation | operator | verified
    verified: bool = False
    simulated: bool = True


@dataclass(frozen=True)
class TransferEstimate:
    mode_min: float                     # most likely transfer duration (incl. boarding)
    lo_min: float
    hi_min: float
    platform_case: str                  # SAME | DIFFERENT | UNKNOWN
    preset: str
    preset_label: str
    source: str
    verified: bool
    explanation: str


def estimate_transfer(profile: StationProfile | None, arr_platform: str | None, dep_platform: str | None,
                      preset: str = "LIGHT", walking_min: float | None = None,
                      cfg: FogConfig = DEFAULT) -> TransferEstimate:
    mult, label = cfg.presets.get(preset, cfg.presets["LIGHT"])
    if profile is None:
        base, lo, hi, source, verified, simulated = (cfg.default_transfer_min, cfg.default_transfer_min * 0.7,
                                                     cfg.default_transfer_min * 1.5, "default", False, False)
    else:
        base, lo, hi = profile.transfer_min, profile.lo_min, profile.hi_min
        source, verified, simulated = profile.source, profile.verified, profile.simulated
    why = []
    if walking_min is not None and walking_min > 0:
        base = float(walking_min)
        lo, hi = base * (1 - cfg.transfer_spread), base * (1 + cfg.transfer_spread)
        why.append(f"you said the change takes about {round(base)} min")
        source = "passenger"
    if arr_platform and dep_platform and arr_platform == dep_platform:
        case = "SAME"
        base, lo, hi = min(base, cfg.same_platform_min), min(lo, cfg.same_platform_min * 0.6), min(hi, cfg.same_platform_min * 1.6)
        why.append(f"both trains use platform {arr_platform}")
    elif arr_platform and dep_platform:
        case = "DIFFERENT"
        why.append(f"platform {arr_platform} to platform {dep_platform}")
    else:
        case = "UNKNOWN"
        base, lo, hi = base + cfg.unknown_platform_extra_min / 2, lo, hi + cfg.unknown_platform_extra_min
        why.append("platforms are not known yet, so we allow extra time (conservative fallback)")
    base, lo, hi = base * mult, lo * mult, hi * mult
    if mult != 1.0:
        why.append(f"{label.lower()} (×{mult:g})")
    origin = {"default": "a default estimate (not verified station data)", "simulation": "simulated station data (not verified)",
              "operator": "an operator estimate", "verified": "verified station data",
              "passenger": "your own estimate"}.get(source, source)
    text = f"About {round(base)} min ({round(lo)}–{round(hi)}): " + "; ".join(why) + f". Based on {origin}."
    return TransferEstimate(round(base, 1), round(lo, 1), round(max(hi, base), 1), case, preset, label, source,
                            verified and not simulated, text)
