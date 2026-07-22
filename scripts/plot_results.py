#!/usr/bin/env python3
"""Plot the permitted diagnostics and evaluate the recovered QPSK symbols."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


PROJECT = Path(__file__).resolve().parents[1]
DATA = PROJECT / "data"
RESULTS = PROJECT / "results"
SAMPLE_RATE = 25e6
DURATION = 0.2
FFT_SIZE = 8192
N_FRAMES = 241


def load_complex(path: Path) -> np.memmap:
    if not path.exists() or path.stat().st_size == 0:
        raise RuntimeError(f"Missing or empty complex capture: {path}")
    if path.stat().st_size % np.dtype(np.complex64).itemsize:
        raise RuntimeError(f"Complex capture has an invalid byte count: {path}")
    return np.memmap(path, dtype=np.complex64, mode="r")


def waterfall(samples: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if samples.size < FFT_SIZE:
        raise RuntimeError("Capture is too short for the requested FFT")
    starts = np.linspace(0, samples.size - FFT_SIZE, N_FRAMES, dtype=np.int64)
    window = np.hanning(FFT_SIZE).astype(np.float32)
    spectra = np.empty((N_FRAMES, FFT_SIZE), dtype=np.float32)
    for row, start in enumerate(starts):
        segment = np.asarray(samples[start : start + FFT_SIZE])
        power = np.abs(np.fft.fftshift(np.fft.fft(segment * window))) ** 2
        spectra[row] = 10.0 * np.log10(power + 1e-20)
    spectra -= np.max(spectra, axis=1, keepdims=True)
    times = (starts + FFT_SIZE / 2) / SAMPLE_RATE
    freqs = np.fft.fftshift(np.fft.fftfreq(FFT_SIZE, 1.0 / SAMPLE_RATE))
    return times, freqs, spectra


def dominant_track(freqs: np.ndarray, spectra: np.ndarray, reference_hz: float | None = None) -> np.ndarray:
    usable = (freqs > -9e6) & (freqs < 9e6)
    usable_indices = np.flatnonzero(usable)
    if reference_hz is None:
        average = np.mean(spectra[:, usable], axis=0)
        reference_hz = float(freqs[usable_indices[int(np.argmax(average))]])
    local = np.abs(freqs - reference_hz) <= 400e3
    local_indices = np.flatnonzero(local)
    return freqs[local_indices[np.argmax(spectra[:, local], axis=1)]]


def save_waterfall(
    path: Path,
    title: str,
    times: np.ndarray,
    freqs: np.ndarray,
    spectra: np.ndarray,
    track: np.ndarray,
    nominal_hz: float,
) -> None:
    fig, ax = plt.subplots(figsize=(10, 5.5), constrained_layout=True)
    image = ax.imshow(
        spectra.T,
        origin="lower",
        aspect="auto",
        extent=[times[0], times[-1], freqs[0] / 1e6, freqs[-1] / 1e6],
        cmap="viridis",
        vmin=-42,
        vmax=0,
    )
    ax.plot(times, track / 1e6, color="white", linewidth=1.2, label="tracked spectral line")
    ax.axhline(nominal_hz / 1e6, color="red", linewidth=1.0, linestyle="--", label="nominal line")
    ax.set(title=title, xlabel="Time (s)", ylabel="Baseband frequency (MHz)")
    ax.legend(loc="upper right")
    fig.colorbar(image, ax=ax, label="Relative power (dB)")
    fig.savefig(path, dpi=160)
    plt.close(fig)


def plot_profiles() -> None:
    correction = np.loadtxt(DATA / "doppler_correction.txt")
    simulation = np.loadtxt(DATA / "doppler_simulation.txt")
    fig, ax = plt.subplots(figsize=(8, 4.5), constrained_layout=True)
    ax.plot(correction[:, 0], correction[:, 1] / 1e3, label="correction profile")
    ax.plot(simulation[:, 0], simulation[:, 1] / 1e3, label="simulation profile")
    ax.axhline(0, color="black", linewidth=0.7)
    ax.set(title="Time-compressed Doppler profiles", xlabel="Time (s)", ylabel="Frequency (kHz)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.savefig(RESULTS / "doppler_profile.png", dpi=160)
    plt.close(fig)


def constellation_metrics() -> dict[str, object]:
    path = RESULTS / "recovered_soft_symbols.i8"
    raw = np.fromfile(path, dtype=np.int8)
    if raw.size < 20_000:
        raise RuntimeError(f"Recovered soft-symbol file is unexpectedly short: {raw.size} bytes")
    raw = raw[: raw.size - raw.size % 2]
    symbols = raw[0::2].astype(np.float32) / 127.0 + 1j * raw[1::2].astype(np.float32) / 127.0
    symbols = symbols[int(0.10 * symbols.size) :]
    if symbols.size > 250_000:
        symbols = symbols[:: max(1, symbols.size // 250_000)]

    labels = (symbols.real >= 0).astype(np.int8) + 2 * (symbols.imag >= 0).astype(np.int8)
    centers: list[complex] = []
    occupancies: list[float] = []
    residuals: list[np.ndarray] = []
    for label in range(4):
        cluster = symbols[labels == label]
        occupancies.append(float(cluster.size / symbols.size))
        center = complex(np.mean(cluster)) if cluster.size else complex(np.nan, np.nan)
        centers.append(center)
        if cluster.size:
            residuals.append(np.abs(cluster - center) ** 2)
    rms_spread = float(np.sqrt(np.mean(np.concatenate(residuals))))
    min_radius = float(min(abs(center) for center in centers))
    recovered = bool(min(occupancies) > 0.10 and min_radius > 0.55 and rms_spread < 0.55)

    fig, ax = plt.subplots(figsize=(6, 6), constrained_layout=True)
    plot_symbols = symbols[:: max(1, symbols.size // 50_000)]
    ax.scatter(plot_symbols.real, plot_symbols.imag, s=2, alpha=0.16, color="tab:blue", rasterized=True)
    ax.scatter([c.real for c in centers], [c.imag for c in centers], s=70, marker="x", color="red", label="cluster means")
    ax.axhline(0, color="gray", linewidth=0.7)
    ax.axvline(0, color="gray", linewidth=0.7)
    ax.set(
        title="Recovered QPSK constellation (published HRD physical layer)",
        xlabel="Soft component 1",
        ylabel="Soft component 2",
        xlim=(-1.2, 1.2),
        ylim=(-1.2, 1.2),
        aspect="equal",
    )
    ax.grid(True, alpha=0.25)
    ax.legend()
    fig.savefig(RESULTS / "recovered_constellation.png", dpi=180)
    plt.close(fig)

    return {
        "soft_bytes": int(raw.size),
        "symbols_analyzed": int(symbols.size),
        "cluster_occupancies": occupancies,
        "cluster_centers": [[float(c.real), float(c.imag)] for c in centers],
        "rms_cluster_spread": rms_spread,
        "minimum_cluster_radius": min_radius,
        "four_qpsk_clusters_recovered": recovered,
    }


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    plot_profiles()

    before = load_complex(RESULTS / "before_doppler.c64")
    after = load_complex(RESULTS / "after_doppler.c64")
    if before.size != after.size:
        raise RuntimeError(f"Pre/post capture lengths differ: {before.size} versus {after.size}")

    times, freqs, before_spectrum = waterfall(before)
    after_times, after_freqs, after_spectrum = waterfall(after)
    after_track = dominant_track(after_freqs, after_spectrum)
    nominal_hz = float(np.median(after_track))
    before_track = dominant_track(freqs, before_spectrum, nominal_hz)
    before_error = before_track - nominal_hz
    after_error = after_track - nominal_hz
    before_rms_hz = float(np.sqrt(np.mean(before_error**2)))
    after_rms_hz = float(np.sqrt(np.mean(after_error**2)))
    centered = bool(after_rms_hz < 20_000 and after_rms_hz < 0.25 * before_rms_hz)

    save_waterfall(
        RESULTS / "before_correction_waterfall.png",
        "Before Doppler correction",
        times,
        freqs,
        before_spectrum,
        before_track,
        nominal_hz,
    )
    save_waterfall(
        RESULTS / "after_correction_waterfall.png",
        "After Doppler correction",
        after_times,
        after_freqs,
        after_spectrum,
        after_track,
        nominal_hz,
    )

    metrics: dict[str, object] = {
        "sample_rate_hz": SAMPLE_RATE,
        "capture_complex_samples": int(before.size),
        "tracked_nominal_line_hz": nominal_hz,
        "before_frequency_rms_hz": before_rms_hz,
        "after_frequency_rms_hz": after_rms_hz,
        "doppler_visibly_centered": centered,
    }
    metrics.update(constellation_metrics())
    (RESULTS / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")

    print(f"Before-correction tracked frequency RMS: {before_rms_hz:.1f} Hz")
    print(f"After-correction tracked frequency RMS: {after_rms_hz:.1f} Hz")
    print(f"Doppler correction visibly centered signal: {centered}")
    print(f"Four QPSK constellation clusters recovered: {metrics['four_qpsk_clusters_recovered']}")
    print(f"Constellation RMS cluster spread: {metrics['rms_cluster_spread']:.4f}")


if __name__ == "__main__":
    main()
