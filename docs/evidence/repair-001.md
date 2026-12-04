# First exact-head CI diagnosis
Revision 83f71a18c3178440509d1c4351272cf2f4d7f785, run 47320731978, Ubuntu 22.04/Python 3.11 job 144999257434: 73 passed, 2 failed.
- F1/public API: importing the export submodule overwrote the package-level export callable. Repair: rename internal module to exporters and update imports, retaining the public SDK function. The original round-trip test is unchanged.
- E1/canvas lifecycle: Qt idle callback tried to access a deleted C++ canvas after a redraw. Repair: invalidate pending draw before widget retirement, remove navigation widget before canvas, avoid duplicate redraw on result selection. The original GUI lifecycle test is unchanged.
- CI action runtimes upgraded following the observed Node 20 warning.
Reverification: exact-head CI required; no pass asserted before results.
