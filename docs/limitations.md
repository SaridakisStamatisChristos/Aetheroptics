# Scope, limitations and verification

AetherOptics 1.0.0rc1 is an educational/research optical workstation, not a certified instrument or a commercial lens-design replacement.

- **Geometry:** planar finite-element rays, ideal thin lenses, homogeneous real-index media and s/p power transport. No vector Maxwell, 3D prescriptions, coatings, birefringent ray tracing or coherent ray-to-field coupling.
- **Wave:** monochromatic scalar propagation and explicitly declared Fourier-plane conventions. Finite periodic FFT windows, sampling, padding and crop losses matter. A completed run can carry validity warnings; use strict sampling when appropriate and verify convergence. Multi-source intensity records do not have a complex phase.
- **Resource guard:** default estimated numerical working set 512 MiB; `memory_budget_mib` on a wave experiment may be set explicitly to an integer 64–1024. Padded dimensions never exceed 2048 per axis. This is a conservative planning estimate, not an OS-enforced RSS limit; Python, Qt, FFT scratch, metrics and encoder overhead can add memory. Prefer the default on small machines. W4 uses 768 MiB explicitly, not silent downsampling.
- **Platform:** Windows and Ubuntu 22.04/24.04, Python 3.11/3.12. Native launch and 150% scaling tested by automation. Ubuntu needs the listed system Qt libraries; FFmpeg/ffprobe are optional for compute and mandatory for MP4. Offline wheels must match the target platform. Windows offline runtime uses socket auditing rather than OS network isolation.
- **Integration:** typed neutral exchange is implemented; no live sibling integration or G–L capability claimed.
- **Evidence:** baseline commit `961fbc42aa5890bbfe735fe3107d71c2999f612c`, [run 47327112747](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/runs/47327112747), all seven jobs passed. W4 was explicitly blocked on that revision. Consolidation adds a bounded opt-in and a mandatory measured W4 run. No result for the new revision is asserted here. Automated PNG/screenshot generation is not human visual review. See [ledger](evidence/requirements.json) for exact evidence and remaining independent reference, interaction and fixture gaps.
- **License:** MIT applies to the application's source; dependency, Qt and codec obligations are separate. See [notices](../THIRD_PARTY_NOTICES.md).

Do not treat the release candidate as a fully accepted v1.0 until all hard gates are verified or an explicit owner deviation is recorded.
