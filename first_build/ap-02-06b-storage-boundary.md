# AP-2.6B Storage Boundary ADR

- Date: 2026-12-28
- Status: owner-selected direction; limited synthetic two-UID boundary and handshake accepted. Production AP-2.6B is not accepted, and the executed cleanup revision is blocked for reuse.
- Canonical owners: this ADR owns the boundary decision and acceptance status; [the execution-evidence document](ap-02-06b-execution-evidence.md) owns the curated execution payloads; `src/bloodclaw/storage/boundary.py` owns the spike protocol. ARCHITECTURE.md, DESIGN.md, and the Phase 2 plan link here instead of creating a second policy registry.

## Owner decisions

1. Keep the literal requirement that no outside-root file is created or modified and that unsafe opens fail closed before `_migrate()` or other user-data writes.
2. Withdraw the earlier active-sidecar residual approval for the current design. The owner explicitly rejected accepting the proc-fd/post-check implementation after the swap-restore proof.
3. Use a dedicated storage worker with a distinct OS identity. AP-2.5 and AP-2.7 must not build on the current SQLite open path.
4. Initially authorize only the ADR and fail-closed handshake spike. Subsequent explicit owner approvals authorized the digest-pinned synthetic two-UID execution on Laptop-2 and removal of local test artifacts. Production Storage/IPC migration remains a separate authorization.

## Blocking evidence

Main-agent execution on Python 3.12.3 and SQLite 3.45.1 established the following.

- An strace probe of `file:/proc/self/fd/<fd>?mode=rw` observed `readlink` on the proc-fd link followed by `newfstatat` and `openat` on the resolved database pathname. The descriptor supplied to Python is therefore not an SQLite inode pin on this runtime.
- A real `Storage` probe swapped WAL and SHM dirents to outside inodes immediately before the real `_migrate()`, then restored the original dirents immediately before the final verification. `Storage.open()` returned without error, `_migrate()` ran once, all four verification calls ran, and the outside WAL and SHM grew from zero to 189552 and 32768 bytes. The final dirent/inode checks passed even though SQLite had written through the outside inodes.

Post-checks cannot provide the literal guarantee against an active same-UID swap-restore attacker: the write has already happened, and restoring the dirent removes the evidence before the check.

## Decision

Run storage in a dedicated worker under a distinct, explicitly configured storage UID. That UID exclusively owns the mode-`0700` data root. The gateway must not open the mutable database or its sidecars directly. Storage commands use a typed Unix-socket protocol; both peers authenticate the exact peer UID with Linux `SO_PEERCRED`. The worker requires its real and effective UIDs to match the configured storage UID and validates the data-root ownership/mode before serving, and completes migrations before accepting storage commands.

If the distinct identity, worker, credential provider, or transport is unavailable, the production gateway boundary reports `storage:isolation_unavailable`. An exact peer-UID mismatch reports `storage:peer_denied`; a malformed or mismatched handshake reports `storage:handshake_failed`. The unwired spike exposes the corresponding unprefixed stable codes `isolation_unavailable`, `peer_denied`, and `handshake_failed`; the production adapter must add the `storage:` prefix at its boundary. Every case fails closed. The gateway never falls back to in-process SQLite, never automatically reconnects to replay an uncertain command, and never treats a successful handshake as approval for a storage mutation.

The first spike implements only a versioned, bounded handshake over connected Unix sockets and a gateway client that fails closed when no worker is available. It does not move existing `Storage` methods, publish a listener path, or wire the gateway to the new boundary.

## Alternatives considered and rejected

- **More proc-fd or dirent post-checks:** defeated by pathname reopen and swap-restore.
- **Bubblewrap, Landlock, chroot, or mount-path confinement alone:** on a shared filesystem, a same-UID racer can plant a hardlink beneath the allowed root and modify the shared outside inode through it.
- **In-memory `serialize`/`deserialize` with full-image publication per commit:** not a drop-in design. Independent in-memory connections do not preserve the existing multi-connection transaction semantics, and a crash between the in-memory commit and file publication introduces a new atomicity/recovery window. It also invalidates WAL-centric recovery and snapshot plans.
- **Native fd-pinned SQLite VFS:** mechanically viable but not selected. It requires ABI-critical main/WAL/SHM/journal callbacks, native packaging work, and a substantially larger security-test matrix.

## Spike security contract

- Protocol name `bloodclaw-storage-v1`, one strict JSON object per message, newline framing, maximum 4096 bytes, and one absolute monotonic deadline across connect, send, every receive, and response. Each socket operation receives only the remaining time, so a slow-drip peer cannot extend the handshake indefinitely.
- A fixed-format random nonce binds each response to its request. Unknown keys, wrong types, malformed or excessively nested JSON, oversized or pipelined frames, EOF, nonce mismatch, and protocol mismatch fail closed.
- Client and server validate exact expected peer UIDs before accepting application data. Gateway and storage UIDs must be distinct, nonzero, and within the platform uid_t range used by the spike.
- Both peers require real and effective UIDs to match, preventing setuid identity splitting. The worker also reuses the canonical private-directory checks for the data root before serving a connected peer.
- Errors are stable type-only codes. Credentials, real account names, socket contents, and operating-system error text are not logged or returned. Cleanup failures preserve the primary error with a type-only note or fail closed when no primary error exists.
- Identity, real-identity, credential, nonce, and monotonic-clock providers and timeout values are injectable for deterministic tests. Injected synthetic identities are not evidence of a real second-UID deployment.

## Spike evidence (2026-12-28)

- Local `uv run --locked pytest -q tests/component/test_storage_boundary.py`: **24 passed, 8 subtests passed in 0.18s**. The broader Config/Storage/Bootstrap/CLI/boundary/turn-persistence/no-follow selection: **177 passed, 50 subtests passed in 18.82s**.
- Local Mypy: **30 source files clean**. Ruff: **all checks passed; 68 files formatted**. Isolated S scan, `git diff --check`, and `.github/scripts/check.py feat/phase-0-audit`: **exit 0**.
- Laptop-2 verified an exact 122-file working-tree manifest under CPython 3.12.3 before this evidence-only ADR update; no code or test file changed afterward: **362 passed, 1 skipped in 15.96s** with `-m 'not live' --ignore=tests/live`; Mypy 30 clean, Ruff/format 68 clean, isolated S clean, and trace replay **3/3**. The run ended with `laptop2_ap26b_spike_verify_ok`. Both disposable snapshot paths and manifests were absent afterward, older local probe scripts were removed, and local/remote helper-process counts were zero.
- Final independent static review turn 4: **ACCEPT as a limited spike — no remaining blocker**. The reviewer executed no repository tests; the results above are main-agent or explicitly identified Laptop-2 command output.

## Real synthetic two-UID evidence (2026-12-28)

- The executed package was digest-pinned and independently accepted for that limited execution in review turn 7. Package manifest SHA-256 was `901e26cdfe1f563d5aebbcbabc828bc3b0b90f76ee156fb63ef71af72be8c7c5`; provisioning, run, and cleanup SHA-256 values were `4714fe9721f2069372f875e589791e656bb5d995a8014bc3f4e62bf356aac40a`, `a6bb24330d542d6018a089ebf9a4c6763cfe5e3a00c8a22e5534a2588e6130b8`, and `9f3d61801dada1ad78b4871295fd422a189b009e69ec49c988e4950bf698a53f`. The cleanup revision is blocked for reuse as detailed below.
- After explicit owner approval, Laptop-2 verified the transferred digests and unused identities/paths. Bounded remote provisioning ended with `provision_ok` and exit 0 after all three manifest passes. Independent pre-run checks confirmed identities 981/982/983/984, modes, inactive units, and every root-script digest.
- The real run ended with `attack_denied:read`, `create`, `symlink`, `hardlink`, `rename`, and `swap_restore`, followed by `attack_gateway_ok`, `boundary_attacks_ok`, `two_uid_boundary_ok`, and exit 0. Before/after/final content and metadata snapshot comparisons passed.
- Independent post-run checks found all three units inactive with `Result=success` and `ExecMainStatus=0`. Journals contained `storage_worker_listening`, `storage_worker_handshake_ok`, `gateway_handshake_ok`, `attack_denied:socket`, and `attack_unrelated_ok`. Sentinel hashes remained `8c3f1beafa25c4795cafa112272c65cc416dc37b6b1afbed5d457a838f6b7262` (database), `f9bf0212b68528206e400f811829dea79e2ccac31d8275aec5f5ce41435dad84` (outside), and `504e1ab37074551264ddb2acb2c1e8a36e4b164db893537b9238df2f30d32a11` (attack source). Only `gateway.sqlite` remained in the data root; all attack artifacts, the runtime directory, and test processes were absent.
- The complete privacy-normalized payload record is [the execution-evidence document](ap-02-06b-execution-evidence.md), SHA-256 `549b41886676f0d28cb73020ce4bd7f8251f701c5113ac5e1121868b7da6d0e8`. It preserves 26 payloads plus the original manifest. Original remote manifest SHA-256 is `b6d3d2364fdf690ef7fea5b6db4c81c0a23a1d85bb99d45d643167f84c259d9b`; sanitized payload manifest SHA-256 is `2c27d33703d46000c47e7bdb49b915a29f7af2faaec6d3777f36f5360eca5063`. Only the remote account UID/localized timestamp and localized file-type wording were normalized; every other payload is byte-identical.
- Independent review turn 8 returned **ACCEPT** for the limited synthetic OS permission boundary and exact 981↔982 handshake. This is main-agent remote execution evidence, not reviewer execution. It does not prove OS-level `SO_PEERCRED` `peer_denied`, active worker-side outside-write resistance, production Storage/IPC migration, listener publication, bootstrap/CLI wiring, or SQLite access.

### Cleanup defect and closed manual recovery

- The executed `cleanup.sh` revision `9f3d61801dada1ad78b4871295fd422a189b009e69ec49c988e4950bf698a53f` stopped before deletion with `cleanup_conflict:group:0`. Bash `GROUPS` is a special numeric array, so the declared test-group names were never iterated. Review turn 8 independently reproduced the semantics and rates this **HIGH for any future reuse of that cleanup revision**. It does not invalidate the completed boundary run, which had already finished and whose evidence was preserved.
- Before any future reliance, rename the array to a non-special name at declaration and both loops, initialize `expected` explicitly per iteration, audit other special-variable collisions, regenerate the complete digest chain, add a hostile-caller-`GROUPS` regression proving that only the four named test groups are validated/deleted, and exercise the fixed cleanup at the real root boundary on the next authorized execution. No standalone rerun is required for the completed execution.
- The approved manual recovery runbook was followed without changing package files or digests. Independent preflight validated the exact manifest, units, root copies, trees, identities, modes, mounts, symlinks, and processes. Fixed manual commands removed only the three units, three root copies, three trees, three users, and four groups. Independent absence checks ended with `remote_provisioned_resources_absent`; review turn 8 confirmed that this execution's system-resource cleanup is closed.
- Local test artifacts were removed after their evidence chain was verified remotely; repositories, session notes, and older unrelated temporary artifacts were preserved. Remote journal entries were not vacuumed or altered; their curated marker excerpts are preserved in the evidence document. Final staging removal completed after curated evidence commit `300e0a71be59035129bd37396a8755df060aef23` and its evidence blob were verified: the remote package, approval file, and evidence directory were deleted with exit 0, marker `remote_staging_absent`, and an empty remote `/tmp/bloodclaw-boundary*` glob. No provisioned resources or staging artifacts remain on either machine.

## Verification boundaries and deferred listener inputs

The spike proves real AF_UNIX socket framing, strict handshake validation, injected-identity credential decisions, real/effective-UID divergence rejection, an absolute slow-drip deadline, primary-preserving cleanup, and fail-closed absence behavior. It has no production storage wiring and no user-visible CLI effect. Injected synthetic identities are not a real two-UID proof.

Nonblocking items deferred to listener design:

- `StorageGatewayClient.handshake_connected` computes its deadline outside a `try`; an injected clock that raises can escape raw. Production `time.monotonic` cannot raise, but the listener should normalize this injection-only path.
- EOF, timeout/reset, and `ValueError` have different stable error codes. Preserve fail-closed behavior but unify operator semantics where appropriate.
- Add remaining response/request schema branches, UID edges, socket-path validation, and worker receive-timeout negatives.
- Review strict decoder handling of `NaN`/`Infinity` and cross-chunk pipelined frames; current schema checks neutralize the former and the one-shot connection bounds the latter.
- Listener/path ownership and publication, an OS-level `SO_PEERCRED` `peer_denied` negative, active worker-side outside-write attempts, full Storage/IPC migration, production user-boundary proof, coherent-revision CI, and packaging evidence remain outstanding. The completed synthetic attack negatives do not close these production items.

Required sequence after the limited synthetic proof:

1. [x] Obtain separate authorization for real two-UID provisioning and prove symlink, hardlink, rename, and swap-restore attempts fail at the synthetic OS boundary. Review turn 8 accepted this limited evidence only.
2. Design socket-path ownership/publication and migrate the canonical Storage API behind the authenticated worker without an in-process fallback. Add the deferred `peer_denied` and active worker-side outside-write negatives.
3. Re-run migration, multi-connection, crash-recovery, CLI, packaging, and independent-review evidence at the real production boundary, including the corrected cleanup revision.
4. Only after the literal production boundary is accepted may AP-2.5 and AP-2.7 resume.

The spike has no production behavior to roll back because it is intentionally not wired into `Storage.open()` or bootstrap. It imports the candidate private-directory helper, so it is not an independently committable patch: keep it with the experimental config work or remove both together until a coherent redesign package is authorized.
