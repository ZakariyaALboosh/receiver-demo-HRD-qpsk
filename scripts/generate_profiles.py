#!/usr/bin/env python3
"""Generate opposite-sign, time-compressed Doppler profiles."""

from pathlib import Path

import numpy as np


PROJECT = Path(__file__).resolve().parents[1]
DATA = PROJECT / "data"
DURATION_S = 0.2
PEAK_HZ = 150_000.0


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    times = np.linspace(0.0, DURATION_S, 201)
    correction_hz = PEAK_HZ * np.cos(np.pi * times / DURATION_S)
    simulation_hz = -correction_hz

    np.savetxt(
        DATA / "doppler_correction.txt",
        np.column_stack((times, correction_hz)),
        fmt=["%.6f", "%.6f"],
    )
    np.savetxt(
        DATA / "doppler_simulation.txt",
        np.column_stack((times, simulation_hz)),
        fmt=["%.6f", "%.6f"],
    )

    opposite_error = float(np.max(np.abs(correction_hz + simulation_hz)))
    print(f"Generated {len(times)} Doppler points over {DURATION_S:.3f} s")
    print(f"Correction endpoints: {correction_hz[0]:.1f} Hz to {correction_hz[-1]:.1f} Hz")
    print(f"Simulation endpoints: {simulation_hz[0]:.1f} Hz to {simulation_hz[-1]:.1f} Hz")
    print(f"Maximum opposite-sign profile error: {opposite_error:.3g} Hz")


if __name__ == "__main__":
    main()
