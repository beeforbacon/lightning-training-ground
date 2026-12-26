# Step 2 Code Review and Verification

Reviewed October 19, 2026. Scope: the private local tool installer, two-LND compatibility harness, tests, and related instructions. This is a review by the implementing agent, not an independent audit. Step 3 has not started.

## Resolved findings
| Finding | Change | Verification |
| --- | --- | --- |
| Installing one component before verifying the next could leave a partial toolset | Stage both verified components, then switch the managed directory; restore previous tools if activation fails | Bad second-archive and activation-error regression checks; actual offline reinstall |
| An install could overlap a running lab or another installer | Shared/exclusive toolchain file lock held for the operation | Contention regression check |
| Generic cached Core checksum filenames could collide across updates | Cache each component/version separately | Stale-metadata regression check and actual offline installation using the version-specific layout |
| Some shutdown errors could prevent remaining children from receiving cleanup attempts | Continue through all owned processes on expected OS/subprocess errors | Simulated stop-failure regression check |
| Failed runs lacked explicit outcome, and shutdown failures could lose diagnostic state | Write passed/failed outcome; remove run state only after complete success | Failed-start regression check and reviewed live-run JSON |
| A missing executable entry could skip an integrity check | Require exactly the manifest's executable set before launching | Incomplete-record regression check |
| Seeing any loopback listener did not prove all intended services were listening | Compare the complete owned listener set with all seven expected ports | Missing/extra-port regression checks and real two-node run |

## Checks performed
- `python3 -m unittest discover -s tests -v`: **17 passed**.
- `python3 scripts/install_tools.py --offline`: signatures, archive pins, extraction, and installation succeeded using version-specific cache directories.
- `python3 scripts/check_stack.py`: **passed** with explicit outcome, authenticated/unauthenticated RPC checks, all expected loopback listeners, clean exit codes, released ports, and removed run data.
- Fresh artifacts downloaded from the official HTTPS sources into a temporary local installation with an isolated GPG keyring. Signatures and hashes passed, extracted binary records matched the active installation, and scratch files were removed. Final cache scoping was also tested separately after that download check.
- Local document links, ignored tool/data paths, and whitespace/diff checks verified before commit.

## Removed waste and remaining scope
Removed approximately 148.7 MiB of unused LiT evaluation downloads and scratch output. Retained the active Bitcoin Core/LND release archives and keys for offline verification. No third-party Python packages, global tool installations, or background services were added.

No remaining blocking issue was identified for the Step 2 startup/shutdown scope. A process/host crash can interrupt activation or leave disposable processes/data behind; this is not a crash-safe service manager. No hostile-same-user isolation or independent security audit is claimed. Payments, scenarios, persistent restart recovery, TLS mismatch behavior, UI, CI, and other platforms remain unverified future work.
