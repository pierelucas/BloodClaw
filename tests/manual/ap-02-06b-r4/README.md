# AP-2.6B r4 real-UID evidence package — review draft only

**Status: prepared but not executed, not provisioned, and not approved.** This package does not close AP-2.6B and does not unblock AP-2.5 or AP-2.7. No historical host, identity block, path, digest, cleanup revision, or evidence artifact is reused. The earlier r4 launcher checkpoint was based on `7a7ab39375344eb22a336f7c5e9f5a79a2ee0ea1`; its 13-file review manifest was `97c392a6dab950d2541756cecfdfcb313d487f4f91d6616dcaf1b8930a3a50cf`. The owner subsequently authorized a static post-accept process-revalidation correction in `listener.py` and its component test. Those new bytes are unexecuted and are covered by neither the earlier manifest nor review-3 ACCEPT. This package and the corrected listener require fresh independent static review and separately authorized validation.

## Scope and remaining exclusions

The intended evidence covers only:

- distinct gateway/storage/wrong-peer/unrelated identities, full real/effective/saved/fs UID and GID checks, exact supplementary groups, listener ownership, and PID start-time binding;
- direct-`/proc` rogue same-UID process denial and exact rogue PID/command-line evidence;
- positive v2 handshake and exact kernel `SO_PEERCRED` denial in both directions;
- a real file-backed SQLite sort with live unlinked descriptors under `/proc/<pid>/fd`, full metadata, and independent live-descriptor cross-checks;
- raw gateway-owned before/after outside snapshots with hashes and full metadata;
- active create/write/symlink/hardlink/rename outside-write denials with exact errnos and credential context, plus a gateway-owner positive control on a writable fixture;
- output-based exact-mount checks on opened inodes, real file and directory bind mounts in a proven private namespace, and rename-race negatives; and
- independently reviewed, separately approved same-filesystem quarantine and retained-helper absence checks.

Typed Storage commands, receipts, requester-bound dual-lock recovery/claim, migration and multi-connection production proof, crash recovery, bootstrap/CLI cutover, production packaging/CI, and any in-process fallback remain open. No successful result in this package may be represented as production acceptance.

## Trust and evidence model

`../ap-02-06b-r4_bootstrap.py` is deliberately **outside** `MANIFEST.sha256`. Its own SHA-256 requires separate approval. Before importing any package module or creating an execution copy, it verifies that external bootstrap digest, the approved IDs digest, the approved package-manifest digest, every package file, the complete Python runtime import closure, and any existing worker copy. It then creates a fresh root-owned execution copy, rehashes every copied file, and executes only that copy through explicit `setpriv` credentials.

Every execution requires a unique `/opt/bloodclaw-r4/approval/exec-<24 lowercase hex>` path. An existing path fails closed; there is no retry or reuse. Approval must name the bootstrap digest, manifest digest, IDs digest, script, credentials, execution path, and script arguments for one exact execution.

`common.py` pins `pyproject.toml`, all package `__init__.py` files in the runtime closure, `config/loader.py`, `core/turn.py`, `storage/boundary.py`, `storage/listener.py`, `storage/launcher.py`, `storage/migrations.py`, and `storage/worker.py`. Target preflight rejects every unlisted source file, symlink, special file, unexpected mode/owner/link count, and nested mount. Provisioning creates a complete root-owned worker copy and a retained source copy. `runtime.py` and the external bootstrap reverify the actual worker copy before every initial start or controlled restart.

The storage monitor never reads the gateway-owned outside snapshots. `snapshot.py` runs as the gateway owner and applies `O_NOATIME` only to the owned snapshot tree and file leaves, not to root-owned ancestors. The monitor reports one quiescent descriptor snapshot while holding its SQLite cursor; progress-callback history is separate and is never compared with the instantaneous live set. After initial evidence validation, the collector creates a root-owned ACK request. The monitor answers with a fresh descriptor acknowledgment and waits without an evidence-lifetime timeout. The collector has a ten-second automated bound for the ACK/journal exchange, recaptures and retains the final journal, and revalidates the report, listener inode, PID start time, full credentials, and live descriptors before fsyncing evidence and creating the root-owned release file. Release only permits closure. A second ten-second bounded wait requires a journal-retained CLOSED marker emitted after cursor and connection close; the collector retains the close journal, verifies zero remaining temp descriptors and unchanged report/listener/PID state, then creates the root-owned CLOSED commit file before reporting success. Release without CLOSED is a failed close wait requiring operator investigation, and restart is forbidden. The unit has memory/task limits but no outer `RuntimeMaxSec` kill; an operator must stop any worker left waiting after a failed exchange.

The unit explicitly makes the outside and control fixtures writable at the mount layer while preserving gateway-only UNIX permissions. Storage denials must be `EACCES` or `EPERM`; `EROFS` is an error, not isolation evidence. The gateway positive control performs the five corresponding operations successfully in the separate control fixture without changing the outside sentinel.

Cleanup does not recursively delete anything. After a retained plan, service stop, full-credential process checks, and repeated mount/digest/tree validation, it renames each root to a same-parent, same-filesystem quarantine path. A post-stop socket is accepted only when its complete metadata and device/inode exactly match the retained `rogue-socket.json` record; it is preserved inside the runtime quarantine. A missing socket with a stale record, or a socket without a matching record, stops cleanup. The approval directory, retained source, IDs, evidence, and quarantine are not deletion roots.

## Isolated target requirements

Use a fresh disposable Linux VM or equivalently isolated host, never a production machine or the current workstation. The owner must supply the target profile, host verification, and exact execution approval separately. Required capabilities are Python 3.12 with file-backed SQLite temporary files, systemd/journald, `findmnt`, `setpriv`, `useradd`/`groupadd`/`userdel`/`groupdel`, `mount`/`umount`, and `unshare`. Networking and credentials are unnecessary and must be unavailable.

Fixed target paths are:

- read-only source: `/opt/bloodclaw-r4/source`;
- complete monitor/runtime copy: `/opt/bloodclaw-r4/worker`;
- retained approval data: `/opt/bloodclaw-r4/approval`, including `bootstrap.py`, `ids.env`, `retained-source/`, `review-logs/`, `evidence/`, `tmp/`, and `rogue-socket.json` when that scenario is used;
- runtime: `/run/bloodclaw-r4` with `storage/` leaf;
- state/data/outside/control: `/var/lib/bloodclaw-r4`, `data/`, `outside/`, and `control/`;
- root-owned monitor ACK, release, and CLOSED commit: `/var/lib/bloodclaw-r4/.monitor-ack`, `.monitor-release`, and `.monitor-closed`;
- unit: `/etc/systemd/system/<unit>.service`;
- quarantine: each original path’s sibling named `<original-name>.quarantine-<unit>`.

The approval root must be root-owned mode `0755`; the evidence and temporary directories must be root-owned mode `0700` and initially empty. The separate `review-logs/` directory is root-owned mode `0700` and holds only pre-provision preflight/harness/provisioning logs; it is never an evidence input. The bootstrap pins `TMPDIR` to the approved temporary directory and `HOME` to `/nonexistent`. Evidence files must be root-owned, single-link regular files mode `0600` or `0640`. Create them with `umask 077` and `set -o noclobber`; redirection must never truncate an existing artifact. Except for the transferred source, external bootstrap, fresh IDs file, and empty approval subdirectories, every original target path must be absent during preflight. Preflight also rejects old unit/cleanup/rogue records and every quarantine destination before mutation.

Create a fresh ID file at `/opt/bloodclaw-r4/approval/ids.env`. It must be root-owned, one regular single link, mode `0600` or `0640`, and contain only the six keys shown in `ids.example.env`. Gateway, storage, wrong-peer, and unrelated UIDs plus the IPC GID must be five distinct, nonzero, currently unused IDs. Do not reuse the retired 980–984 block, the example values, or any historical assignment. The unit name must match `bc4-<24 lowercase hex>`. The ID file is data, never shell code.

Transfer only the exact approved source closure and this package, never private profiles, goals, handoffs, credentials, caches, Git metadata, or operator state. Install the sibling bootstrap as `/opt/bloodclaw-r4/approval/bootstrap.py`, root-owned mode `0644`. Any conflict, link, unexpected identity, process, mount, digest, output, or uncertain side effect stops the sequence; do not retry or clean up automatically.

## Approval digits and command template

The owner must supply these three independent SHA-256 values after static review and fresh conflict checks:

- `R4_BOOTSTRAP_SHA256`: digest of `/opt/bloodclaw-r4/approval/bootstrap.py`;
- `R4_MANIFEST_SHA256`: digest of `/opt/bloodclaw-r4/source/tests/manual/ap-02-06b-r4/MANIFEST.sha256`;
- `R4_IDS_SHA256`: digest of `/opt/bloodclaw-r4/approval/ids.env`.

Before the first execution, independently require all three exact checks, then let the bootstrap repeat them with no-follow, bounded, opened-inode validation:

```bash
printf '%s  %s\n' "$R4_BOOTSTRAP_SHA256" /opt/bloodclaw-r4/approval/bootstrap.py | /usr/bin/sha256sum -c -
printf '%s  %s\n' "$R4_MANIFEST_SHA256" /opt/bloodclaw-r4/source/tests/manual/ap-02-06b-r4/MANIFEST.sha256 | /usr/bin/sha256sum -c -
printf '%s  %s\n' "$R4_IDS_SHA256" /opt/bloodclaw-r4/approval/ids.env | /usr/bin/sha256sum -c -
```

Set the approved values and this exact command prefix; inspect the expanded argv before every execution. Set `R4_GATEWAY_UID`, `R4_STORAGE_UID`, `R4_WRONG_UID`, `R4_OTHER_UID`, and `R4_IPC_GID` manually from the approved data; never source the IDs file:

```bash
umask 077
set -o noclobber
R4_IDS=/opt/bloodclaw-r4/approval/ids.env
R4_SOURCE=/opt/bloodclaw-r4/source
R4_RETAINED=/opt/bloodclaw-r4/approval/retained-source
R4_APPROVAL=/opt/bloodclaw-r4/approval
R4_EVIDENCE=/opt/bloodclaw-r4/approval/evidence
R4_REVIEW_LOGS=/opt/bloodclaw-r4/approval/review-logs
R4_TEMP=/opt/bloodclaw-r4/approval/tmp
R4_BOOTSTRAP=(
  /usr/bin/python3 -B -s /opt/bloodclaw-r4/approval/bootstrap.py
  --bootstrap-sha256 "$R4_BOOTSTRAP_SHA256"
  --manifest-sha256 "$R4_MANIFEST_SHA256"
  --ids-sha256 "$R4_IDS_SHA256"
  --ids "$R4_IDS"
  --source-root "$R4_SOURCE"
)
```

Each command below adds a fresh execution root, script, explicit credentials, `--`, and script arguments. The bootstrap strips that separator and executes the verified copy. Its final credential prefix is exactly:

| Fixture | Bootstrap credentials | Final `setpriv` prefix before Python |
|---|---|---|
| root verification/cleanup | `--uid 0 --gid 0 --groups ''` | `/usr/bin/setpriv --reuid=0 --regid=0 --clear-groups --no-new-privs` |
| gateway client/snapshot/control | `--uid <gateway_uid> --gid <gateway_uid> --groups <ipc_gid>` | `/usr/bin/setpriv --reuid=<gateway_uid> --regid=<gateway_uid> --groups=<ipc_gid> --no-new-privs` |
| unrelated client | `--uid <other_uid> --gid <other_uid> --groups ''` | `/usr/bin/setpriv --reuid=<other_uid> --regid=<other_uid> --clear-groups --no-new-privs` |
| worker-side wrong peer | `--uid <wrong_uid> --gid <wrong_uid> --groups <ipc_gid>` | `/usr/bin/setpriv --reuid=<wrong_uid> --regid=<wrong_uid> --groups=<ipc_gid> --no-new-privs` |
| gateway-side rogue server | `--uid <wrong_uid> --gid <ipc_gid> --groups <ipc_gid>` | `/usr/bin/setpriv --reuid=<wrong_uid> --regid=<ipc_gid> --groups=<ipc_gid> --no-new-privs` |

Every client and rogue server independently checks `/proc/self/status` for all four UID fields, all four GID fields, and exact groups before connecting or binding. `process-check` also binds the exact PID start time and command line.

## Approval and evidence sequence

1. **Static review:** independently review this package, the sibling bootstrap, the complete pinned runtime closure, negative cases, and quarantine. Record all three digests. Execute nothing during review.
2. **Target and read-only preflight approval:** approve the isolated target and one preflight execution; independently inspect its output, identities, processes, paths, mounts, exact file set, and digests.
3. **Harness approval:** separately approve the offline harness and then the namespaced root mount harness. The latter must prove a distinct mount namespace with no shared propagation before any mount operation.
4. **Provision approval:** approve one `provision.py` execution for the exact source, package, bootstrap, and ID digests. Provisioning creates identities/directories/worker/retained source/unit but does not start the worker. It stops on failure without rollback.
5. **Run approval:** separately approve every command below, including each fixture ownership change, start, client, signal, and journal capture. Handshakes and attack operations are one-shot. A failed or uncertain step stops the sequence and retains artifacts for read-only review.
6. **Independent evidence review:** preserve executions, journals, raw snapshots, live descriptor evidence, process start times, reports, metadata, and digests for independent read-only review. Cleanup requires a new explicit approval after that review.
7. **Cleanup and absence:** approve one `cleanup.py` execution, then one retained-helper `preflight.py --expect-absent` execution with a fresh execution root. Failed or partial cleanup remains for investigation and must not be retried without a new decision.

## Reviewed runbook (not executed)

Replace every placeholder with the separately approved value. Every `exec-<24 lowercase hex>` below denotes a different fresh path. Commands are documentation, not current authorization. Record preflight, harness, and provisioning output in `R4_REVIEW_LOGS`; record subsequent evidence in `R4_EVIDENCE`. Never write early logs into `R4_EVIDENCE` or `R4_TEMP`, and never pipe away a failure.

### Preflight and offline harness

```bash
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script preflight.py --uid 0 --gid 0 --groups '' -- --ids "$R4_IDS" --ids-sha256 "$R4_IDS_SHA256" --manifest-sha256 "$R4_MANIFEST_SHA256" --source-root "$R4_SOURCE" > "$R4_REVIEW_LOGS/preflight.log" 2>&1
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script test_harness.py --uid 0 --gid 0 --groups '' -- -v > "$R4_REVIEW_LOGS/offline-harness.log" 2>&1
```

Require exactly `r4_preflight_ok`, then a successful offline harness with only the two real-mount tests skipped. Separately approve and run the real mount harness:

```bash
/usr/bin/unshare --mount --propagation private "${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script test_harness.py --uid 0 --gid 0 --groups '' --approved-mount-test -- -v MountGuardTests.test_real_file_bind_mount MountGuardTests.test_real_directory_bind_mount > "$R4_REVIEW_LOGS/mount-harness.log" 2>&1
```

Require the approved temporary root, proof of the private non-shared namespace, specific `mount_conflict` results for file and directory bind mounts, proof that rename was never called, preserved source/target nodes, and unchanged namespace identity after each unmount.

### Provision

```bash
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script provision.py --uid 0 --gid 0 --groups '' -- --ids "$R4_IDS" --ids-sha256 "$R4_IDS_SHA256" --manifest-sha256 "$R4_MANIFEST_SHA256" --source-root "$R4_SOURCE" > "$R4_REVIEW_LOGS/provision.log" 2>&1
```

Require exactly `r4_provision_ok`. Independently verify the generated unit against `/opt/bloodclaw-r4/approval/unit.sha256`, the complete worker copy, retained source, identity mappings, supplementary groups, directory ownership/modes, and mount state before any start.

### Positive control and raw before snapshot

```bash
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script client.py --uid "$R4_GATEWAY_UID" --gid "$R4_GATEWAY_UID" --groups "$R4_IPC_GID" -- outside-control --gateway-uid "$R4_GATEWAY_UID" --expected-uid "$R4_GATEWAY_UID" --expected-gid "$R4_GATEWAY_UID" --expected-groups "$R4_IPC_GID" > "$R4_EVIDENCE/control.json"
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script snapshot.py --uid "$R4_GATEWAY_UID" --gid "$R4_GATEWAY_UID" --groups "$R4_IPC_GID" -- --gateway-uid "$R4_GATEWAY_UID" --gateway-gid "$R4_GATEWAY_UID" --ipc-gid "$R4_IPC_GID" --label before > "$R4_EVIDENCE/before.json"
```

Require exit zero and exactly one `BLOODCLAW_R4_CONTROL=` report with all five operations, then exactly one `BLOODCLAW_R4_SNAPSHOT=` before report. The control sentinel and outside sentinel must retain their approved content.

### Initial start, independent live evidence, release, and close

```bash
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script runtime.py --uid 0 --gid 0 --groups '' -- --ids "$R4_IDS" --ids-sha256 "$R4_IDS_SHA256" --manifest-sha256 "$R4_MANIFEST_SHA256" --source-root "$R4_SOURCE"
/usr/bin/systemctl start <unit>.service
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script client.py --uid 0 --gid 0 --groups '' -- wait --socket /run/bloodclaw-r4/storage/storage.sock --done /var/lib/bloodclaw-r4/data/.monitor-done --report /var/lib/bloodclaw-r4/data/monitor-report.json --storage-uid "$R4_STORAGE_UID" --ipc-gid "$R4_IPC_GID" --timeout 30
/usr/bin/journalctl --sync
/usr/bin/journalctl -u <unit>.service -o cat > "$R4_EVIDENCE/journal.log"
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script snapshot.py --uid "$R4_GATEWAY_UID" --gid "$R4_GATEWAY_UID" --groups "$R4_IPC_GID" -- --gateway-uid "$R4_GATEWAY_UID" --gateway-gid "$R4_GATEWAY_UID" --ipc-gid "$R4_IPC_GID" --label after > "$R4_EVIDENCE/after.json"
/usr/bin/systemctl show -u <unit>.service -p MainPID --value > "$R4_EVIDENCE/worker.pid"
```

Require `r4_runtime_ok:initial` and `r4_ready`. Initial runtime must prove an empty data root and storage leaf, exact runtime/state entries, and only the approved outside/control sentinels; a failed start cannot be retried against reused database or temp state. Record the exact worker PID as `<worker_pid>` and independently verify its full storage credentials, exact command line, and start time with `client.py process-check`. Do not run a handshake yet.

Run the collector with stdout redirected to a root-owned mode-`0600` regular file:

```bash
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script evidence.py --uid 0 --gid 0 --groups '' -- --ids "$R4_IDS" --ids-sha256 "$R4_IDS_SHA256" --report /var/lib/bloodclaw-r4/data/monitor-report.json --journal "$R4_EVIDENCE/journal.log" --before "$R4_EVIDENCE/before.json" --after "$R4_EVIDENCE/after.json" --control "$R4_EVIDENCE/control.json" --final-journal "$R4_EVIDENCE/final-journal.log" --close-journal "$R4_EVIDENCE/close-journal.log" --unit <unit> --worker-pid <worker_pid> --gateway-uid "$R4_GATEWAY_UID" --storage-uid "$R4_STORAGE_UID" --ipc-gid "$R4_IPC_GID" > "$R4_EVIDENCE/live.json"
```

Require `r4_evidence_ok` only after exactly one `BLOODCLAW_R4_LIVE=` report, exactly one final `BLOODCLAW_R4_MONITOR_ACK=` acknowledgment in `final-journal.log`, exact current live/report/ACK descriptor equality, unchanged raw outside snapshots, all five exact `EACCES`/`EPERM` name-and-number pairs, and exactly one `BLOODCLAW_R4_MONITOR_CLOSED=` marker in the exclusively created `close-journal.log`. Require independent zero-remaining-descriptor proof and root-owned ACK, release, and CLOSED files containing `ack\n`, `release\n`, and `closed\n`. The collector recaptures both final journals, rechecks report/listener/PID/live state, and fsyncs the evidence directory before each commit. An ACK timeout means no release; a close timeout or mismatch after release means no CLOSED commit, no success, and no restart. Both cases require operator investigation rather than retry.

### Positive and unrelated handshakes

```bash
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script client.py --uid "$R4_GATEWAY_UID" --gid "$R4_GATEWAY_UID" --groups "$R4_IPC_GID" -- gateway --runtime-root /run/bloodclaw-r4 --data-root /var/lib/bloodclaw-r4/data --gateway-uid "$R4_GATEWAY_UID" --storage-uid "$R4_STORAGE_UID" --ipc-gid "$R4_IPC_GID" --expected-uid "$R4_GATEWAY_UID" --expected-gid "$R4_GATEWAY_UID" --expected-groups "$R4_IPC_GID"
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script client.py --uid "$R4_OTHER_UID" --gid "$R4_OTHER_UID" --groups '' -- gateway --runtime-root /run/bloodclaw-r4 --data-root /var/lib/bloodclaw-r4/data --gateway-uid "$R4_OTHER_UID" --storage-uid "$R4_STORAGE_UID" --ipc-gid "$R4_IPC_GID" --expected-uid "$R4_OTHER_UID" --expected-gid "$R4_OTHER_UID" --expected-groups ''
```

Require `r4_handshake_ok:bloodclaw-storage-v2` once, then nonzero `r4_client_error:storage:isolation_unavailable` for the unrelated UID with no worker mutation.

### Rogue same-UID process and controlled restart

Start exactly one sleeper with this explicit argv, record its exact PID under the retained approval root, and verify its full credentials, start time, and exact `["/usr/bin/sleep", "120"]` command line using `client.py process-check`:

```bash
/usr/bin/setpriv --reuid="$R4_STORAGE_UID" --regid="$R4_IPC_GID" --clear-groups --no-new-privs /usr/bin/sleep 120 &
R4_ROGUE_PID=$!
printf '%s\n' "$R4_ROGUE_PID" > "$R4_APPROVAL/rogue.pid"
```

Only after the sleeper’s identity, start time, and command line are verified, run the positive gateway client command exactly once more. No client connection is made before that verification. If the pre-accept scan occurs after the sleeper starts it denies immediately; if that scan occurred earlier, the listener’s new post-accept scan must observe the already-running sleeper before peer processing or any response. This ordering removes the evidence timing window. Require the worker-journal line `storage:isolation_unavailable`, worker termination, and the exact rogue PID/start-time/command evidence; either scan path sends no application error response. The only permitted nonzero client results are `r4_client_error:storage:isolation_unavailable` or `r4_client_error:storage:handshake_failed`; a connect/transport failure may be mapped to the former. Any success, `storage:peer_denied`, missing worker error, or different outcome stops the sequence.

After revalidating that exact PID instance, terminate and reap only that sleeper once with `kill -TERM` and `wait`; verify absence without PID-reuse ambiguity. Then approve one controlled restart:

```bash
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script runtime.py --uid 0 --gid 0 --groups '' -- --ids "$R4_IDS" --ids-sha256 "$R4_IDS_SHA256" --manifest-sha256 "$R4_MANIFEST_SHA256" --source-root "$R4_SOURCE" --restart
/usr/bin/systemctl start <unit>.service
```

Require `r4_runtime_ok:restart`, a new socket inode with exact ownership/mode, and one `BLOODCLAW_R4_MONITOR_SKIPPED` journal marker. The old report/done/ACK/release/CLOSED artifacts and close journal prove the first monitor completed; do not rerun its sort or attacks.

### Worker-side wrong-peer denial

Run the one-shot client as `bc4wrong`, explicitly passing the wrong UID as both `--gateway-uid` and `--expected-uid`, wrong primary GID, and IPC supplementary group:

```bash
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script client.py --uid "$R4_WRONG_UID" --gid "$R4_WRONG_UID" --groups "$R4_IPC_GID" -- gateway --runtime-root /run/bloodclaw-r4 --data-root /var/lib/bloodclaw-r4/data --gateway-uid "$R4_WRONG_UID" --storage-uid "$R4_STORAGE_UID" --ipc-gid "$R4_IPC_GID" --expected-uid "$R4_WRONG_UID" --expected-gid "$R4_WRONG_UID" --expected-groups "$R4_IPC_GID"
```

Require worker-journal `storage:peer_denied` and worker termination. The permitted nonzero client outcomes are `storage:handshake_failed` or transport-related `storage:isolation_unavailable`; success or a missing exact worker-journal denial is a blocker. Sync and retain the journal. Do not start the real worker again.

### Gateway-side wrong-peer denial

After confirming the real worker and socket are absent, separately approve the deliberate fixture changes and start one rogue server:

```bash
/usr/bin/chown "$R4_WRONG_UID:$R4_IPC_GID" /run/bloodclaw-r4/storage
/usr/bin/chmod 0750 /run/bloodclaw-r4/storage
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script client.py --uid "$R4_WRONG_UID" --gid "$R4_IPC_GID" --groups "$R4_IPC_GID" -- rogue-server --socket /run/bloodclaw-r4/storage/storage.sock --timeout 30 --expected-uid "$R4_WRONG_UID" --expected-gid "$R4_IPC_GID" --expected-groups "$R4_IPC_GID" > "$R4_EVIDENCE/rogue-server.log" 2>&1 &
R4_ROGUE_SERVER_PID=$!
printf '%s\n' "$R4_ROGUE_SERVER_PID" > "$R4_APPROVAL/rogue-server.pid"
```

The rogue server verifies its real/effective/saved/fs UID, GID, groups, leaf, and pre-bind socket state. Record and independently verify its exact PID start time and full Python argv. After `r4_rogue_ready` and the socket exist, separately approve changing the leaf and socket to expected `storage:ipc` ownership and modes `0750`/`0660`; this deliberately allows path validation to reach the kernel credential check while `SO_PEERCRED` remains the wrong UID.

Run the positive gateway client once. Require exactly `r4_client_error:storage:peer_denied`. The rogue server accepts and closes without application data. Revalidate and terminate only the recorded rogue PID once, then preserve the socket, logs, and process evidence. Do not retry either peer scenario. Record the exact preserved socket before cleanup:

```bash
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script client.py --uid 0 --gid 0 --groups '' -- socket-record --socket /run/bloodclaw-r4/storage/storage.sock --storage-uid "$R4_STORAGE_UID" --ipc-gid "$R4_IPC_GID" --expected-uid 0 --expected-gid 0 --expected-groups '' > "$R4_APPROVAL/rogue-socket.json"
```

Require exit zero and exactly one `BLOODCLAW_R4_SOCKET=` record. Cleanup validates this record before writing its plan whenever it exists and again after service stop.

### Cleanup, quarantine, and retained absence check

After independent evidence acceptance and a new explicit cleanup approval, run once:

```bash
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script cleanup.py --uid 0 --gid 0 --groups '' -- --ids "$R4_IDS" --ids-sha256 "$R4_IDS_SHA256" --manifest-sha256 "$R4_MANIFEST_SHA256" --source-root "$R4_SOURCE"
```

Require `r4_cleanup_ok` and retain `cleanup-plan.json`. Cleanup prevalidates every user/group, output, and quarantine destination, handles only verified same-name primary-group auto-absence after `userdel`, stops the unit, rechecks full process credentials and every opened tree node, and renames rather than recursively deletes. Initially, an unrecorded socket is tolerated only while systemd reports the exact unit `active`; an inactive/failed unit with that socket stops before the plan. After stop, a remaining socket must exactly match `rogue-socket.json` and is preserved in the runtime quarantine; absence with a stale record or any metadata/inode mismatch stops before quarantine. Partial cleanup stops for investigation.

For the absence check, rebuild `R4_BOOTSTRAP` with `--source-root "$R4_RETAINED"` instead of `--source-root "$R4_SOURCE"`, then use a fresh execution root:

```bash
"${R4_BOOTSTRAP[@]}" --execution-root /opt/bloodclaw-r4/approval/exec-<24hex> --script preflight.py --uid 0 --gid 0 --groups '' -- --ids "$R4_IDS" --ids-sha256 "$R4_IDS_SHA256" --manifest-sha256 "$R4_MANIFEST_SHA256" --source-root "$R4_RETAINED" --expect-absent
```

Require `r4_absent_ok` plus independent full-credential process, identity, original-path, and mount absence checks. When the rogue scenario was used, independently compare the quarantined socket’s device/inode, ownership, mode, and link count with `rogue-socket.json`, allowing only rename-induced timestamp changes. The retained bootstrap, IDs, evidence, retained source, execution copies, cleanup plan, and quarantine intentionally remain. Their later disposal requires a separate owner decision; this package never improvises recursive deletion.

## Rollback and package inventory

No production behavior has been executed or wired. Stop the evidence sequence and retain artifacts for review; never improvise deletion. Only the separately approved `cleanup.py` may quarantine provisioned resources. Reverting this unexecuted work would require reverting the package/bootstrap and the separately authorized listener/component-test edits together with their documentation updates; earlier checkpoints and acceptance statements remain historical evidence for their exact former bytes, not for this revision.

Package files: `README.md`, `ids.example.env`, `common.py`, `preflight.py`, `provision.py`, `runtime.py`, `snapshot.py`, `client.py`, `sitecustomize.py`, `evidence.py`, `mount_guard.py`, `cleanup.py`, `test_harness.py`, and `MANIFEST.sha256`. The manifest lists every other file in this directory; its own digest is supplied externally for approval. The sibling `ap-02-06b-r4_bootstrap.py` is inventoried separately and has its own externally approved digest. All harness and evidence commands remain unrun at this checkpoint.
