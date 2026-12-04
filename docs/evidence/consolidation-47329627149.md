# Bounded W4 repair verification

Revision `58f9d6c8ed9cf02a2381e4944a66c5d1d6a03ff1`, [run 47329627149](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/runs/47329627149). All seven jobs passed.

| Workload | Median (seconds) | State |
|---|---:|---|
| W1 | 0.0600374 | MEASURED |
| W2 | 1.5207984 | MEASURED |
| W3 | 0.0784701 | MEASURED |
| W4 | 2.2195865 | MEASURED |
| W5 | 5.2357887 | MEASURED |
| W6 | 0.1770251 | MEASURED |
| W7 | 66.4183735 | MEASURED |

W4 retains the original 1024² grid, 2× padding and three planes, with explicit estimated 768 MiB budget; default 512 MiB guard remains. The benchmark now fails on a rejected workload or power/plane-count mismatch instead of recording a successful run with a blocked W4. Raw samples and environment: [artifact 15839157749](https://github.com/SaridakisStamatisChristos/Aetheroptics/actions/runs/47329627149/artifacts/15839157749). These are CI-runner observations, not target-hardware promises. Post-visual-repair verification is separate.
