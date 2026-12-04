# Laboratory workflow
1. Install with install.sh or install.ps1. Open a project from examples in the desktop.
2. Select a component and edit SI parameters in the inspector, apply, or drag the selected component on the ray bench. Use Undo/Redo to restore revisions.
3. Run; review detector metrics, power ledger and model/sampling warnings. Change wave plane and linear/log/phase views; click the heatmap for an actual sample.
4. Save the project. For sealed reproducible runs use CLI run --out. Open a sealed run from the history panel. Use a typed parameter sweep and export data or figures.
5. For MP4 use render with one of the film JSON files. Wave films require computed sweep frames; a static image is rejected. FFmpeg and ffprobe must be installed locally.
