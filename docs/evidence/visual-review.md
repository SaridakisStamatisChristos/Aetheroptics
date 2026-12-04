# Baseline visual review — 961fbc4

Inspected actual PNG files from [Ubuntu desktop](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/runs/47327112747/artifacts/15837114878), [Windows desktop](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/runs/47327112747/artifacts/15838390596) and [scientific output](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/runs/47327112747/artifacts/15837533913).

- Six 1920 × 1080 scientific PNGs: reflection/prism/lens plots expose axes and detector/ledger values; Airy and Young patterns have dark wide linear views. A logarithmic gallery rendering makes the sidelobes more legible while preserving numerical data. The quarter-wave example's final analyzer produces linear polarization; the gallery now depicts the intermediate waveplate state and labels it by element ID.
- Ubuntu native screenshots: all three 1920 × 1080; main panels and controls visible. Diagnostics occupy considerable vertical space.
- Windows native screenshots: all three 1028 × 1037 on the constrained CI virtual display; titles and axes clipped despite smoke test success.
- Repair: compact screens start in plot focus, with all docks recoverable from View and project operations from Project. Stacked plots are selected for compact displays. Native smoke now checks title bounding boxes. Updated PNG gallery uses explicit relative dB scale where appropriate.
- Status: baseline visual review completed; repaired visuals require new artifact review. No human-user acceptance, golden-image corpus, or full SVG clipping review asserted.

The scientific profile graphic uses the center-row intensity samples of the baseline Airy and double-slit sealed screen arrays, peak-normalized and rounded to six decimals. Only a central physical ROI is shown; the original fields and warnings remain in the run archive.

The embedded desktop thumbnail is a downscaled lossy WebP derived from the actual Ubuntu double-slit PNG, SHA-256 `bca9205389768dc53e59708e512f78b6c3a0f03b5610d15dc463ab479cef01da`. Full resolution is in the linked artifact.
