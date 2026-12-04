<div align="center">

<img src="docs/assets/optical-workspaces.svg" alt="AetherOptics conceptual optics banner" width="100%">

# AetherOptics

**A local-first scientific optical workstation for Windows and Ubuntu.**

[![CI](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/workflows/ci.yml/badge.svg)](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/workflows/ci.yml)
![Python 3.11–3.12](https://img.shields.io/badge/Python-3.11%20%7C%203.12-blue)
![CPU](https://img.shields.io/badge/compute-CPU-147d83)
![License MIT](https://img.shields.io/badge/license-MIT-green)

</div>

AetherOptics joins an editable optical bench, scalar wave laboratory and polarization workbench with a single typed scientific engine. It is designed to work locally, without a GPU, account, subscription or cloud API. **Current status: 1.0.0rc1**, not a certified instrument or a claim that every original acceptance criterion has closed.

## Workspaces

| Laboratory | Capabilities |
|---|---|
| Geometrical rays | Finite mirrors, ideal lenses, circles, prisms, interfaces, stops; Snell, TIR, s/p Fresnel branches and detector power |
| Paraxial imaging | Reduced-angle ABCD matrices, focal lengths, conjugates, magnification and afocal systems |
| Scalar wave | Complex fields, Gaussian/plane sources, apertures, gratings, phase masks, Fresnel, angular spectrum, Fraunhofer and ideal Fourier plane |
| Polarization | Jones elements, retarders, Stokes, ellipses and incoherent ensembles |
| Experiments | Typed editing, undo/redo, sampling warnings, probes, pinned results, sweeps and computed timelines |
| Publication | JSON, CSV, NPZ, SVG, PNG and real FFmpeg MP4, with run provenance |

## Actual desktop and scientific output

<p align="center"><a href="https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/runs/47327112747/artifacts/15837114878"><img src="docs/assets/desktop-double-slit.webp" width="360" alt="Actual downscaled Ubuntu double slit desktop screenshot"></a></p>

*Actual baseline desktop screenshot. Click for full-resolution captures.*

<img src="docs/assets/computed-profiles.svg" alt="Actual computed Airy and Young interference intensity profiles, central region" width="100%">

*Computed data from the sealed baseline runs; plotted central samples, not an analytic substitute.*

The [verified baseline run](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/runs/47327112747) produced actual native screenshots and computed graphics, not mockups. Open the following archives and extract the named files:

| Artifact | Actual contents |
|---|---|
| [Windows desktop screenshots](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/runs/47327112747/artifacts/15838390596) | `native-screenshots/thin-lens.png`, `double-slit.png`, `quarter-wave.png` |
| [Ubuntu desktop screenshots](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/runs/47327112747/artifacts/15837114878) | Same three native views at 150% scaling |
| [Scientific gallery and films](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/runs/47327112747/artifacts/15837533913) | Six calculated PNG/SVG figures: reflection, prism, thin lens, Airy, interference and quarter-wave; three full 1080p MP4s |

These GitHub archives have a retention limit. Reproduce the gallery locally with `python tools/release_evidence.py gallery` from the installed environment, or capture actual Qt windows with `python tools/native_smoke.py screenshots` on a graphical desktop. The banner is original illustrative artwork, not a screenshot. [Visual review and responsive-layout repair](docs/evidence/visual-review.md) records the baseline Windows clipping issue and how it is being addressed.

## Architecture

```mermaid
flowchart LR
  UI[Qt desktop] --> SDK[Typed Python SDK]
  CLI[CLI] --> SDK
  SDK --> V[SI validation and resource guards]
  V --> R[Planar ray and Fresnel engine]
  V --> A[ABCD imaging]
  V --> W[Scalar Fourier optics]
  V --> P[Jones and Stokes]
  R --> S[Immutable scientific result]
  A --> S
  W --> S
  P --> S
  S --> M[Measurements and comparisons]
  S --> H[Hashed run records]
  M --> X[Plots and timeline]
  H --> E[JSON CSV NPZ SVG PNG]
  X --> F[Local FFmpeg MP4]
```

All solver paths share the same validation, scientific conventions and records; presentation state does not change scientific inputs. Workers are bounded and cancel cooperatively.

## Quick start

Python 3.11 or 3.12. Windows:
```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
.\aether.ps1 doctor --json
.\aether.ps1 gui examples\thin-lens.aopt.json
```

Ubuntu:
```bash
sudo apt-get install -y libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-xinerama0 libxcb-xkb1 libxcb-shape0 libxcb-randr0 libxcb-xfixes0 libxcb-sync1 libxcb-shm0 libxcb-render0 libxcb-util1 ffmpeg
bash ./install.sh
./aether.sh doctor --json
./aether.sh gui examples/double-slit.aopt.json
```
FFmpeg/ffprobe are required for video only; use a build with libx264. No GPU required. Offline: prepare `python tools/wheelhouse.py prepare wheelhouse` on the intended OS/Python and transfer the intact directory. Use `bash install.sh --offline wheelhouse` or `./install.ps1 -Offline -Wheelhouse wheelhouse`.

## Scientific workflow

```bash
python -m aetheroptics validate examples/double-slit.aopt.json
python -m aetheroptics run examples/double-slit.aopt.json --out outputs/young
python -m aetheroptics inspect outputs/young --json
python -m aetheroptics export outputs/young --format svg --out young.svg
python -m aetheroptics export outputs/young --format npz --out young.npz
python -m aetheroptics sweep examples/thin-lens.aopt.json --spec examples/focal-sweep.json --out outputs/focal
python -m aetheroptics render examples/young-film.json --out young.mp4
```

```python
from aetheroptics import load_project, run, export
p = load_project("examples/double-slit.aopt.json")
r = run(p, output_dir="outputs/young")
f = r.field("screen")
x, intensity = r.profile("screen")
export(r, "png", "young.png")
```

### Included editable experiments

Reflection · Snell refraction · total internal reflection · prism dispersion · thin lens · telescope · single slit · double slit · Airy disk · Gaussian beam · Malus law · quarter wave · crossed polarizers.

### Mathematical conventions

SI units, float64 and complex128; optical path length is the segment sum of refractive index times length. Snell: $n_1\sin\theta_1=n_2\sin\theta_2$. Reduced-angle ABCD matrices act on $(x,n\theta)$; free propagation uses $B=d/n$. Scalar fields use $e^{-i\omega t}$, $I=|U|^2$, and the discrete power integral includes pixel area. Angular-spectrum transfer is $\exp(i z\sqrt{k^2-k_x^2-k_y^2})$ with explicit evanescent policy. Jones/Stokes conventions and finite-window limitations are documented in [science](docs/science.md).

## Observed performance and verification

The six OS/Python jobs and the release-evidence job passed on baseline `961fbc4`. [Measured baseline workloads, raw artifact links and limitations](docs/evidence/baseline-47327112747.md). On that CI runner 4096 rays/40 surfaces took a median 1.53 s; 512² ASM 0.078 s; 10 s 1080p encoding 66.94 s. W4 was resource-blocked at default 512 MiB; the explicit 768 MiB budget repair passed the full 1024², padding 2, three-plane benchmark at a median 2.22 s. [Consolidation benchmark evidence](docs/evidence/consolidation-47329627149.md). These are measurements, not comparative claims or guaranteed times.

```bash
python -m pip install '.[gui,test]'
python -m pytest -v
python benchmarks/run.py --suite base --json benchmark-results.json
```

## Documentation and roadmap

[Scientific models](docs/science.md) · [Tutorial](docs/tutorial.md) · [Limitations](docs/limitations.md) · [Acceptance ledger](docs/evidence/requirements.json) · [Expansion roadmap G–L](docs/roadmap.md) · [Third-party notices](THIRD_PARTY_NOTICES.md).

MIT application source. Optional dependencies, Qt and encoder builds retain their own licenses. G–L remains an explicit future roadmap, including 3D optical prescriptions, advanced wave models and interoperability. No live sibling compatibility or certified optical design claims.

