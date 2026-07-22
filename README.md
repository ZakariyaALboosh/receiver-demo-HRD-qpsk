# Published NOAA-20 HRD Physical-Layer Receiver Synthetic Demo

This project runs the published `X-Band-Decoders/Flowcharts/HRD Demodulator.grc`
physical-layer flowgraph against a synthetic 15 MSymbol/s QPSK recording. It is
not a real NOAA-20 reception and does not implement CCSDS decoding, VIIRS image
reconstruction, `gr-leo`, or SDR hardware support.

## Run

From this directory:

```bash
./run_demo.sh
```

The script checks the installed GNU Radio and gr-satellites environment,
generates the Doppler profiles, compiles both `.grc` files with `grcc`, runs the
generated transmitter, runs the generated receiver, and creates all plots and
checks. The original receiver in `reference/X-Band-Decoders` is never changed.

The demonstrated environment uses GNU Radio 3.10.12.0 and gr-satellites 5.9.0.
If those commands are unavailable, install GNU Radio 3.10, its Qt GUI module,
NumPy, Matplotlib, and gr-satellites before running the script. The project also
contains a shallow clone of gr-satellites for published-source provenance; the
flowgraphs use the installed module and GRC block definition.

## Signal and receiver

The stock-block transmitter implements:

```text
known repeating QPSK symbols
  -> 5/3 rational resampler with RRC taps (roll-off 0.7)
  -> gr-satellites Doppler Correction with the inverted simulation profile
  -> low-level complex Gaussian noise
  -> 0.2-second Head
  -> signed-int16 interleaved IQ file
```

The copied published receiver changes only the local source/sink paths, insertion
of the ready-made Doppler Correction block before the original AGC, and complex
diagnostic sinks before and after correction. Its AGC, 361-tap RRC filter,
order-4 Costas loop, Clock Recovery MM settings, and soft-symbol output chain are
unchanged. The int16 transmitter scale is deliberately modest because the
published IShort-to-Complex block has unity scale and its slow AGC expects a
bounded acquisition input.

GNU Radio 3.10 marks Clock Recovery MM and the retained bypassed Throttle block
as deprecated, but both remain available and worked in the completed run. The
Qt receiver window is retained from upstream; `run_demo.sh` uses the offscreen Qt
backend and closes its event loop after all file processing reaches EOF.

## Layout and outputs

```text
reference/    immutable shallow upstream clones
flowgraphs/   copied receiver GRC, transmitter GRC, and grcc-generated Python
scripts/      permitted Doppler-profile and plotting/checking utilities
data/         Doppler text profiles and generated signed-int16 IQ
results/      soft symbols, complex diagnostics, plots, metrics, and run log
```

Important generated files are:

- `data/doppler_simulation.txt` and `data/doppler_correction.txt`
- `data/synthetic_iq.s16`
- `results/recovered_soft_symbols.i8`
- `results/doppler_profile.png`
- `results/before_correction_waterfall.png`
- `results/after_correction_waterfall.png`
- `results/recovered_constellation.png`
- `results/metrics.json`
- `results/execution.log`

The waterfall check tracks one deterministic spectral line from the repeating
QPSK pattern. The constellation check discards acquisition transients, rebuilds
complex values from the receiver's interleaved signed soft components, and tests
quadrant occupancy, cluster radius, and within-cluster spread.
