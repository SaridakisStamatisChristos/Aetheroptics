# AetherOptics

**Local-first CPU scientific optical laboratory** — implementation candidate, not a certified instrument or verified release.

| Workspace | Scientific model |
|---|---|
| Ray bench | Planar mirrors, finite interfaces, lenses, circles, prisms, sources and detectors |
| Paraxial | Ordered reduced-angle ABCD matrices, conjugates and focal metrics |
| Wave laboratory | Complex scalar fields, masks, Fresnel / angular spectrum / Fraunhofer |
| Polarization | Jones elements, Stokes, incoherent mixtures |
| Analysis | Profiles, power, sweeps, convergence and data/figure/video exports |

## Install

Python 3.11 or 3.12, CPU only. Windows:
```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
.\aether.ps1 doctor --json
.\aether.ps1 gui examples\thin-lens.aopt.json
```
Ubuntu:
```bash
bash ./install.sh
./aether.sh doctor --json
./aether.sh gui examples/double-slit.aopt.json
```
On Ubuntu Qt may require libegl1, libgl1, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-xinerama0, libxcb-xkb1, libxcb-shape0, libxcb-randr0, libxcb-xfixes0, libxcb-sync1, libxcb-shm0, libxcb-render0 and libxcb-util1. FFmpeg and ffprobe are separately installed for MP4. No mandatory GPU or network during simulation.

For offline preparation on the intended OS/Python, run `python tools/wheelhouse.py prepare wheelhouse` to resolve and hash all required wheels. Transfer the directory intact. Use `bash install.sh --offline wheelhouse` or `./install.ps1 -Offline -Wheelhouse wheelhouse`. The installer validates the wheel hashes and platform, disables package-index lookup, installs the enumerated wheels, and runs pip check. Network-isolation and platform evidence are recorded separately.

## Scientific command line
```bash
python -m aetheroptics validate examples/double-slit.aopt.json
python -m aetheroptics run examples/double-slit.aopt.json --out outputs/young
python -m aetheroptics inspect outputs/young --json
python -m aetheroptics export outputs/young --format svg --out young.svg
python -m aetheroptics export outputs/young --format npz --out young.npz
python -m aetheroptics sweep examples/thin-lens.aopt.json --spec examples/focal-sweep.json --out outputs/focal
python -m aetheroptics render examples/young-film.json --out young.mp4
```

## Python SDK
```python
from aetheroptics import load_project, run, export
p = load_project("examples/double-slit.aopt.json")
r = run(p, output_dir="outputs/young")
f = r.field("screen")
x, intensity = r.profile("screen")
export(r, "png", "young.png")
```

## Data flow

```mermaid
flowchart LR
  UI[Qt studio] --> SDK[Typed SDK]
  CLI[CLI] --> SDK
  SDK --> R[Planar rays / ABCD]
  SDK --> W[Scalar Fourier optics]
  SDK --> P[Jones / Stokes]
  R --> S[Hashed scientific record]
  W --> S
  P --> S
  S --> X[SVG PNG CSV NPZ MP4]
```

Explore 13 editable examples in `examples/`. Scientific assumptions and model validity: [science](docs/science.md). [Tutorial](docs/tutorial.md), [limitations](docs/limitations.md), [third-party notices](THIRD_PARTY_NOTICES.md), [acceptance ledger](docs/evidence/requirements.json), [preserved expansion roadmap](docs/roadmap.md). No G–L implementation or live sibling compatibility claimed.
