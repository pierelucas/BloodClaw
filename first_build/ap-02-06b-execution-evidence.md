# AP-2.6B Execution Evidence

- Date: 2026-12-28
- Scope: curated record of the owner-authorized synthetic two-UID execution on Laptop-2. This is main-agent remote execution evidence, not independent reviewer execution and not production Storage/IPC wiring.
- Original remote evidence: 27 files (26 payload entries plus `SHA256SUMS`), all verified before curation.
- Original remote manifest SHA-256: `b6d3d2364fdf690ef7fea5b6db4c81c0a23a1d85bb99d45d643167f84c259d9b`.
- Sanitized payload manifest SHA-256: `2c27d33703d46000c47e7bdb49b915a29f7af2faaec6d3777f36f5360eca5063`.
- Privacy and language normalization: `./local/laptop2-readonly-preflight.log` has the remote account UID redacted and its localized root-directory timestamp replaced by the verified numeric mode. `./local/root-provision-stat.log` has only the localized file-type wording translated to English. Every other payload is byte-identical to the verified remote original. Original hashes are retained below for provenance.
- The original remote account name, local home paths, session environment values, and localized non-English log text are intentionally not republished.

## Original remote manifest

```text
261b9829d079fb9adbb234b58430ac619fe29e427ce283d0f6fb4b5fa6768de5  ./cleanup.log
581b4a874b4324ce3e3e199be28dc0e4c900b47ec62d523453e601ca92ba133f  ./install-provision.log
a5f34cfcc5ee6ceed474292ade09decb65fdb1d9ee59e4d3e27e6ee535f6cc43  ./local-artifacts-removed.log
15fa5f28235ce72d83e00ed28cd14f12ab62b7f82a8b2c0c8ca9e13ef88a20cd  ./local-final-check.log
4eb2cc9ff7e902b83fbd237ead83be91fb0f87b51e2f272d20b3749e18df3212  ./local/evidence-manifest.sha256
75cb7c5039a9e3bb9d005fbe6688bf9ac7b92353d7d1fc82698d35ffd5ef33e6  ./local/install-provision.log
ca3a5a280d47a5fb107027a8240589a02572a80a7472dd0f54088ab7bb142017  ./local/laptop2-readonly-preflight.log
52301159b253db72464a4836d753b5531f2fa57c368c1724533c7a9d65bee620  ./local/laptop2-sudo-check.log
bf6b65e23aca74e0a4cf70bb032bb2056e7d9262cf2a576a629fa8b8992492c9  ./local/local-evidence-transfer.log
e4f180511ef64847860d2a3c8b783bbd837b6b1423e635862f8345cbcab93e12  ./local/local-root-cleanup.log
0fbe1cd3668031a41e822799f58402ac25d9b7a55637341d76b7e94231932d69  ./local/local-tmp-cleanup.log
3de252f6706b09d5a78a8699c7178c326eaaa612f6139edf47cfba6764b23a4f  ./local/polkit-check.log
9767d1b2025a314128ee6f75325eb6bdc14d0131da0310ce7122ad3880d3b0d5  ./local/preflight.log
952d90b7c191a3d82b847f4e82b01f849d7a3e08c98c2814c41b52c70d75f85a  ./local/provision.log
220f3d96448e0348f39b628ebcf1dd3d182cd0d753af28420b28c70c40bfaef2  ./local/root-provision-sha256.log
fcef3cf000ba8aa929fa465ba7416daa7d90d9e79ef03b7eac6f6347532ce063  ./local/root-provision-stat.log
2f2e77a75cbdecb21c11e8931a5ba8d1bca97c422ac814a1d1dd8b1d7a25410a  ./local/root-provision-verify.log
21879a1aca86df8410d8b6faf115b476bf5f781c279130bc07cf2d31050fce84  ./local/transfer.log
c62ac6e7284d6e0c5d895468aec8322d0908dec6b99ddd2a6b215cdc4347c232  ./manual-cleanup-delete.log
b8fc9aa43f233d453cb8ea996327f88639a54e6e061187489cd5c6a005d61faa  ./manual-cleanup-preflight.log
296bc8c202da54ea931252d5911fc6d9b03c56ea7d5cbf660b6e0963aa8be0c0  ./manual-cleanup-verify.log
2fd0eaa21b4b5c80c8bc8a1c228fdffd84c2fea905aa425dc5b20eeaadf7c48a  ./post-run-verify.log
8e6afff9b5b02760ce03c6eb01a5653eee2a8b7ac85019118d3b0da079b8558b  ./pre-run-verify.log
93a2031f94949508fa2ceec60aab4c4604ebeaafce12225f5fe1e87326433195  ./provision.log
306bc6162c9f6c1d2cc6a24b59a2845c0bb65857d2b345c418b84f8d3ac492e5  ./run.log
4cb4757c4c1cbc373929e10b0a4fc1558bfb650c011c4472b9feb52d1535aa9b  ./transfer-verify.log
```

## Sanitized payload manifest

```text
261b9829d079fb9adbb234b58430ac619fe29e427ce283d0f6fb4b5fa6768de5  ./cleanup.log
581b4a874b4324ce3e3e199be28dc0e4c900b47ec62d523453e601ca92ba133f  ./install-provision.log
a5f34cfcc5ee6ceed474292ade09decb65fdb1d9ee59e4d3e27e6ee535f6cc43  ./local-artifacts-removed.log
15fa5f28235ce72d83e00ed28cd14f12ab62b7f82a8b2c0c8ca9e13ef88a20cd  ./local-final-check.log
4eb2cc9ff7e902b83fbd237ead83be91fb0f87b51e2f272d20b3749e18df3212  ./local/evidence-manifest.sha256
75cb7c5039a9e3bb9d005fbe6688bf9ac7b92353d7d1fc82698d35ffd5ef33e6  ./local/install-provision.log
cbf885eb4c0dfd53456190efb5f0cd592ad0e7824f41b1d38bb0775886a34cb7  ./local/laptop2-readonly-preflight.log
52301159b253db72464a4836d753b5531f2fa57c368c1724533c7a9d65bee620  ./local/laptop2-sudo-check.log
bf6b65e23aca74e0a4cf70bb032bb2056e7d9262cf2a576a629fa8b8992492c9  ./local/local-evidence-transfer.log
e4f180511ef64847860d2a3c8b783bbd837b6b1423e635862f8345cbcab93e12  ./local/local-root-cleanup.log
0fbe1cd3668031a41e822799f58402ac25d9b7a55637341d76b7e94231932d69  ./local/local-tmp-cleanup.log
3de252f6706b09d5a78a8699c7178c326eaaa612f6139edf47cfba6764b23a4f  ./local/polkit-check.log
9767d1b2025a314128ee6f75325eb6bdc14d0131da0310ce7122ad3880d3b0d5  ./local/preflight.log
952d90b7c191a3d82b847f4e82b01f849d7a3e08c98c2814c41b52c70d75f85a  ./local/provision.log
220f3d96448e0348f39b628ebcf1dd3d182cd0d753af28420b28c70c40bfaef2  ./local/root-provision-sha256.log
0d059e79edb3553ea68899e10bd417f67cdb13b0cbe4236fe26fd429703c5cdc  ./local/root-provision-stat.log
2f2e77a75cbdecb21c11e8931a5ba8d1bca97c422ac814a1d1dd8b1d7a25410a  ./local/root-provision-verify.log
21879a1aca86df8410d8b6faf115b476bf5f781c279130bc07cf2d31050fce84  ./local/transfer.log
c62ac6e7284d6e0c5d895468aec8322d0908dec6b99ddd2a6b215cdc4347c232  ./manual-cleanup-delete.log
b8fc9aa43f233d453cb8ea996327f88639a54e6e061187489cd5c6a005d61faa  ./manual-cleanup-preflight.log
296bc8c202da54ea931252d5911fc6d9b03c56ea7d5cbf660b6e0963aa8be0c0  ./manual-cleanup-verify.log
2fd0eaa21b4b5c80c8bc8a1c228fdffd84c2fea905aa425dc5b20eeaadf7c48a  ./post-run-verify.log
8e6afff9b5b02760ce03c6eb01a5653eee2a8b7ac85019118d3b0da079b8558b  ./pre-run-verify.log
93a2031f94949508fa2ceec60aab4c4604ebeaafce12225f5fe1e87326433195  ./provision.log
306bc6162c9f6c1d2cc6a24b59a2845c0bb65857d2b345c418b84f8d3ac492e5  ./run.log
4cb4757c4c1cbc373929e10b0a4fc1558bfb650c011c4472b9feb52d1535aa9b  ./transfer-verify.log
```

## Payloads

### `./cleanup.log`

- Original SHA-256: `261b9829d079fb9adbb234b58430ac619fe29e427ce283d0f6fb4b5fa6768de5`
- Sanitized SHA-256: `261b9829d079fb9adbb234b58430ac619fe29e427ce283d0f6fb4b5fa6768de5`
- Transformation: None; byte-identical to the verified original.

```text
./README.md: OK
./bloodclaw-gw-test.service: OK
./bloodclaw-st-test.service: OK
./bloodclaw-unrelated-test.service: OK
./boundary_test.py: OK
./cleanup.sh: OK
./run_boundary_test.sh: OK
./src/bloodclaw/__init__.py: OK
./src/bloodclaw/cli.py: OK
./src/bloodclaw/commands/__init__.py: OK
./src/bloodclaw/commands/registry.py: OK
./src/bloodclaw/config/__init__.py: OK
./src/bloodclaw/config/loader.py: OK
./src/bloodclaw/core/__init__.py: OK
./src/bloodclaw/core/turn.py: OK
./src/bloodclaw/eval/__init__.py: OK
./src/bloodclaw/eval/default_suite/01_runtime_info.json: OK
./src/bloodclaw/eval/default_suite/02_locked_tool.json: OK
./src/bloodclaw/eval/default_suite/03_two_tool_calls.json: OK
./src/bloodclaw/eval/replay.py: OK
./src/bloodclaw/gateway/__init__.py: OK
./src/bloodclaw/gateway/bootstrap.py: OK
./src/bloodclaw/gateway/identity.py: OK
./src/bloodclaw/models/__init__.py: OK
./src/bloodclaw/models/catalog.py: OK
./src/bloodclaw/policy/__init__.py: OK
./src/bloodclaw/policy/engine.py: OK
./src/bloodclaw/providers/__init__.py: OK
./src/bloodclaw/providers/router.py: OK
./src/bloodclaw/storage/__init__.py: OK
./src/bloodclaw/storage/boundary.py: OK
./src/bloodclaw/storage/migrations.py: OK
./src/bloodclaw/storage/worker.py: OK
./src/bloodclaw/tools/__init__.py: OK
./src/bloodclaw/tools/dispatcher.py: OK
./src/bloodclaw/tools/runtime_info.py: OK
./src/bloodclaw/usage/__init__.py: OK
./src/bloodclaw/usage/budget.py: OK
./src/bloodclaw/worker/__init__.py: OK
./src/bloodclaw/worker/isolation.py: OK
cleanup_conflict:group:0
remote_cleanup_exit:1
```

### `./install-provision.log`

- Original SHA-256: `581b4a874b4324ce3e3e199be28dc0e4c900b47ec62d523453e601ca92ba133f`
- Sanitized SHA-256: `581b4a874b4324ce3e3e199be28dc0e4c900b47ec62d523453e601ca92ba133f`
- Transformation: None; byte-identical to the verified original.

```text
remote_root_preflight_absent:/root/bloodclaw-boundary-provision
remote_root_preflight_absent:/root/bloodclaw-boundary-run
remote_root_preflight_absent:/root/bloodclaw-boundary-cleanup
remote_install_provision_exit:0
remote_root_provision_sha256:4714fe9721f2069372f875e589791e656bb5d995a8014bc3f4e62bf356aac40a
remote_root_provision_meta:0:0:700
remote_root_provision_verified
```

### `./local-artifacts-removed.log`

- Original SHA-256: `a5f34cfcc5ee6ceed474292ade09decb65fdb1d9ee59e4d3e27e6ee535f6cc43`
- Sanitized SHA-256: `a5f34cfcc5ee6ceed474292ade09decb65fdb1d9ee59e4d3e27e6ee535f6cc43`
- Transformation: None; byte-identical to the verified original.

```text
local_root_reverify_exit:0
local_root_remove_exit:0
local_root_absence_exit:0
local_root_copy:/root/bloodclaw-boundary-provision absent
local_package:/tmp/bloodclaw-boundary-proposal absent
local_approval:/tmp/bloodclaw-boundary-approval-digests.txt absent
local_cache:/tmp/bloodclaw-boundary-mypy-cache absent
local_helpers:/tmp/bloodclaw-boundary-help.txt and /tmp/bloodclaw-boundary-manifest-check.txt absent
local_evidence:/tmp/bloodclaw-boundary-evidence absent
local_boundary_glob:/tmp/bloodclaw-boundary* absent
local_evidence_logs_preserved_remote:13 manifest-verified files plus this marker
local_repositories_and_session_notes:preserved
local_older_non_boundary_temporary_artifacts:preserved
```

### `./local-final-check.log`

- Original SHA-256: `15fa5f28235ce72d83e00ed28cd14f12ab62b7f82a8b2c0c8ca9e13ef88a20cd`
- Sanitized SHA-256: `15fa5f28235ce72d83e00ed28cd14f12ab62b7f82a8b2c0c8ca9e13ef88a20cd`
- Transformation: None; byte-identical to the verified original.

```text
local_final_absence_recheck_ok
local_tmp_boundary_glob_absent:true
local_repositories_preserved:true
local_root_copy_absence_previously_root_verified:true
```

### `./local/evidence-manifest.sha256`

- Original SHA-256: `4eb2cc9ff7e902b83fbd237ead83be91fb0f87b51e2f272d20b3749e18df3212`
- Sanitized SHA-256: `4eb2cc9ff7e902b83fbd237ead83be91fb0f87b51e2f272d20b3749e18df3212`
- Transformation: None; byte-identical to the verified original.

```text
75cb7c5039a9e3bb9d005fbe6688bf9ac7b92353d7d1fc82698d35ffd5ef33e6  ./install-provision.log
ca3a5a280d47a5fb107027a8240589a02572a80a7472dd0f54088ab7bb142017  ./laptop2-readonly-preflight.log
52301159b253db72464a4836d753b5531f2fa57c368c1724533c7a9d65bee620  ./laptop2-sudo-check.log
bf6b65e23aca74e0a4cf70bb032bb2056e7d9262cf2a576a629fa8b8992492c9  ./local-evidence-transfer.log
e4f180511ef64847860d2a3c8b783bbd837b6b1423e635862f8345cbcab93e12  ./local-root-cleanup.log
0fbe1cd3668031a41e822799f58402ac25d9b7a55637341d76b7e94231932d69  ./local-tmp-cleanup.log
3de252f6706b09d5a78a8699c7178c326eaaa612f6139edf47cfba6764b23a4f  ./polkit-check.log
9767d1b2025a314128ee6f75325eb6bdc14d0131da0310ce7122ad3880d3b0d5  ./preflight.log
952d90b7c191a3d82b847f4e82b01f849d7a3e08c98c2814c41b52c70d75f85a  ./provision.log
220f3d96448e0348f39b628ebcf1dd3d182cd0d753af28420b28c70c40bfaef2  ./root-provision-sha256.log
fcef3cf000ba8aa929fa465ba7416daa7d90d9e79ef03b7eac6f6347532ce063  ./root-provision-stat.log
2f2e77a75cbdecb21c11e8931a5ba8d1bca97c422ac814a1d1dd8b1d7a25410a  ./root-provision-verify.log
21879a1aca86df8410d8b6faf115b476bf5f781c279130bc07cf2d31050fce84  ./transfer.log
```

### `./local/install-provision.log`

- Original SHA-256: `75cb7c5039a9e3bb9d005fbe6688bf9ac7b92353d7d1fc82698d35ffd5ef33e6`
- Sanitized SHA-256: `75cb7c5039a9e3bb9d005fbe6688bf9ac7b92353d7d1fc82698d35ffd5ef33e6`
- Transformation: None; byte-identical to the verified original.

```text
install_provision_exit:0
```

### `./local/laptop2-readonly-preflight.log`

- Original SHA-256: `ca3a5a280d47a5fb107027a8240589a02572a80a7472dd0f54088ab7bb142017`
- Sanitized SHA-256: `cbf885eb4c0dfd53456190efb5f0cd592ad0e7824f41b1d38bb0775886a34cb7`
- Transformation: Remote account UID redacted; localized root-directory timestamp replaced by the verified numeric mode.

```text
remote_uid:<redacted>
python:Python 3.12.3
systemd:systemd 255 (255.4-1ubuntu8.19)
command:sudo:/usr/bin/sudo
command:pkexec:/usr/bin/pkexec
command:setpriv:/usr/bin/setpriv
command:systemd-analyze:/usr/bin/systemd-analyze
command:sha256sum:/usr/bin/sha256sum
display:absent
session_bus:present
remote_test_resources_unused
root_directory_mode:0700
laptop2_readonly_preflight_exit:0
```

### `./local/laptop2-sudo-check.log`

- Original SHA-256: `52301159b253db72464a4836d753b5531f2fa57c368c1724533c7a9d65bee620`
- Sanitized SHA-256: `52301159b253db72464a4836d753b5531f2fa57c368c1724533c7a9d65bee620`
- Transformation: None; byte-identical to the verified original.

```text
laptop2_sudo_noninteractive_exit:0
```

### `./local/local-evidence-transfer.log`

- Original SHA-256: `bf6b65e23aca74e0a4cf70bb032bb2056e7d9262cf2a576a629fa8b8992492c9`
- Sanitized SHA-256: `bf6b65e23aca74e0a4cf70bb032bb2056e7d9262cf2a576a629fa8b8992492c9`
- Transformation: None; byte-identical to the verified original.

```text
local_evidence_chain_preserved_remote
```

### `./local/local-root-cleanup.log`

- Original SHA-256: `e4f180511ef64847860d2a3c8b783bbd837b6b1423e635862f8345cbcab93e12`
- Sanitized SHA-256: `e4f180511ef64847860d2a3c8b783bbd837b6b1423e635862f8345cbcab93e12`
- Transformation: None; byte-identical to the verified original.

```text
4714fe9721f2069372f875e589791e656bb5d995a8014bc3f4e62bf356aac40a  /root/bloodclaw-boundary-provision
local_root_reverify_exit:0
local_root_remove_exit:0
local_root_absence_exit:0
local_root_copy_removed
```

### `./local/local-tmp-cleanup.log`

- Original SHA-256: `0fbe1cd3668031a41e822799f58402ac25d9b7a55637341d76b7e94231932d69`
- Sanitized SHA-256: `0fbe1cd3668031a41e822799f58402ac25d9b7a55637341d76b7e94231932d69`
- Transformation: None; byte-identical to the verified original.

```text
local_absent:/tmp/bloodclaw-boundary-proposal
local_absent:/tmp/bloodclaw-boundary-mypy-cache
local_absent:/tmp/bloodclaw-boundary-approval-digests.txt
local_absent:/tmp/bloodclaw-boundary-help.txt
local_absent:/tmp/bloodclaw-boundary-manifest-check.txt
local_tmp_artifacts_removed_repositories_and_older_artifacts_preserved
```

### `./local/polkit-check.log`

- Original SHA-256: `3de252f6706b09d5a78a8699c7178c326eaaa612f6139edf47cfba6764b23a4f`
- Sanitized SHA-256: `3de252f6706b09d5a78a8699c7178c326eaaa612f6139edf47cfba6764b23a4f`
- Transformation: None; byte-identical to the verified original.

```text
polkit_check_exit:0
```

### `./local/preflight.log`

- Original SHA-256: `9767d1b2025a314128ee6f75325eb6bdc14d0131da0310ce7122ad3880d3b0d5`
- Sanitized SHA-256: `9767d1b2025a314128ee6f75325eb6bdc14d0131da0310ce7122ad3880d3b0d5`
- Transformation: None; byte-identical to the verified original.

```text
digest_ok:provision.sh:4714fe9721f2069372f875e589791e656bb5d995a8014bc3f4e62bf356aac40a
digest_ok:SHA256SUMS:901e26cdfe1f563d5aebbcbabc828bc3b0b90f76ee156fb63ef71af72be8c7c5
digest_ok:run_boundary_test.sh:a6bb24330d542d6018a089ebf9a4c6763cfe5e3a00c8a22e5534a2588e6130b8
digest_ok:cleanup.sh:9f3d61801dada1ad78b4871295fd422a189b009e69ec49c988e4950bf698a53f
digest_ok:boundary_test.py:1cdfbc64fcee00ccbda643cfbdcf14a3b176caa733989d805408e9fe9a9818f4
digest_ok:README.md:7b92f820517ac7c4987dbb278dcac120ebd49c15cea2e9585a4b2ff7bf0d862c
source_tree_match_ok
all_test_resources_unused
graphical_session_markers_present
/usr/bin/pkexec
pkexec version 124
preflight_ok
```

### `./local/provision.log`

- Original SHA-256: `952d90b7c191a3d82b847f4e82b01f849d7a3e08c98c2814c41b52c70d75f85a`
- Sanitized SHA-256: `952d90b7c191a3d82b847f4e82b01f849d7a3e08c98c2814c41b52c70d75f85a`
- Transformation: None; byte-identical to the verified original.

```text
Error accessing /root/bloodclaw-boundary-provision: Permission denied
provision_exit:127
```

### `./local/root-provision-sha256.log`

- Original SHA-256: `220f3d96448e0348f39b628ebcf1dd3d182cd0d753af28420b28c70c40bfaef2`
- Sanitized SHA-256: `220f3d96448e0348f39b628ebcf1dd3d182cd0d753af28420b28c70c40bfaef2`
- Transformation: None; byte-identical to the verified original.

```text
4714fe9721f2069372f875e589791e656bb5d995a8014bc3f4e62bf356aac40a  /root/bloodclaw-boundary-provision
root_provision_sha256_exit:0
```

### `./local/root-provision-stat.log`

- Original SHA-256: `fcef3cf000ba8aa929fa465ba7416daa7d90d9e79ef03b7eac6f6347532ce063`
- Sanitized SHA-256: `0d059e79edb3553ea68899e10bd417f67cdb13b0cbe4236fe26fd429703c5cdc`
- Transformation: Localized file-type wording translated to English; numeric ownership and mode unchanged.

```text
0:0:700:regular file
root_provision_stat_exit:0
```

### `./local/root-provision-verify.log`

- Original SHA-256: `2f2e77a75cbdecb21c11e8931a5ba8d1bca97c422ac814a1d1dd8b1d7a25410a`
- Sanitized SHA-256: `2f2e77a75cbdecb21c11e8931a5ba8d1bca97c422ac814a1d1dd8b1d7a25410a`
- Transformation: None; byte-identical to the verified original.

```text
root_provision_digest_and_metadata_ok
```

### `./local/transfer.log`

- Original SHA-256: `21879a1aca86df8410d8b6faf115b476bf5f781c279130bc07cf2d31050fce84`
- Sanitized SHA-256: `21879a1aca86df8410d8b6faf115b476bf5f781c279130bc07cf2d31050fce84`
- Transformation: None; byte-identical to the verified original.

```text
package_and_approval_transfer_ok
```

### `./manual-cleanup-delete.log`

- Original SHA-256: `c62ac6e7284d6e0c5d895468aec8322d0908dec6b99ddd2a6b215cdc4347c232`
- Sanitized SHA-256: `c62ac6e7284d6e0c5d895468aec8322d0908dec6b99ddd2a6b215cdc4347c232`
- Transformation: None; byte-identical to the verified original.

```text
manual_removed_units
manual_removed_root_copies
manual_removed_test_trees
manual_removed_user:bloodclaw-gw-test
manual_removed_user:bloodclaw-st-test
manual_removed_user:bloodclaw-unrelated-test
manual_removed_group:bloodclaw-gw-test
manual_removed_group:bloodclaw-st-test
manual_removed_group:bloodclaw-ipc-test
manual_removed_group:bloodclaw-unrelated-test
manual_cleanup_delete_ok
```

### `./manual-cleanup-preflight.log`

- Original SHA-256: `b8fc9aa43f233d453cb8ea996327f88639a54e6e061187489cd5c6a005d61faa`
- Sanitized SHA-256: `b8fc9aa43f233d453cb8ea996327f88639a54e6e061187489cd5c6a005d61faa`
- Transformation: None; byte-identical to the verified original.

```text
manual_preflight_package_ok
manual_preflight_unit:bloodclaw-gw-test.service
manual_preflight_unit:bloodclaw-st-test.service
manual_preflight_unit:bloodclaw-unrelated-test.service
manual_preflight_root_copy:provision
manual_preflight_root_copy:run
manual_preflight_root_copy:cleanup
manual_preflight_trees_ok
manual_cleanup_preflight_ok
```

### `./manual-cleanup-verify.log`

- Original SHA-256: `296bc8c202da54ea931252d5911fc6d9b03c56ea7d5cbf660b6e0963aa8be0c0`
- Sanitized SHA-256: `296bc8c202da54ea931252d5911fc6d9b03c56ea7d5cbf660b6e0963aa8be0c0`
- Transformation: None; byte-identical to the verified original.

```text
remote_id_absent:981
remote_id_absent:982
remote_id_absent:983
remote_id_absent:984
remote_name_absent:bloodclaw-gw-test
remote_name_absent:bloodclaw-st-test
remote_name_absent:bloodclaw-ipc-test
remote_name_absent:bloodclaw-unrelated-test
remote_path_absent:/opt/bloodclaw-boundary-test
remote_path_absent:/var/lib/bloodclaw-boundary-test
remote_path_absent:/run/bloodclaw-boundary-test
remote_path_absent:/etc/systemd/system/bloodclaw-gw-test.service
remote_path_absent:/etc/systemd/system/bloodclaw-st-test.service
remote_path_absent:/etc/systemd/system/bloodclaw-unrelated-test.service
remote_root_copy_absent:/root/bloodclaw-boundary-provision
remote_root_copy_absent:/root/bloodclaw-boundary-run
remote_root_copy_absent:/root/bloodclaw-boundary-cleanup
remote_provisioned_resources_absent
```

### `./post-run-verify.log`

- Original SHA-256: `2fd0eaa21b4b5c80c8bc8a1c228fdffd84c2fea905aa425dc5b20eeaadf7c48a`
- Sanitized SHA-256: `2fd0eaa21b4b5c80c8bc8a1c228fdffd84c2fea905aa425dc5b20eeaadf7c48a`
- Transformation: None; byte-identical to the verified original.

```text
Result=success
ExecMainStatus=0
Id=bloodclaw-st-test.service
ActiveState=inactive
SubState=dead
Result=success
ExecMainStatus=0
Id=bloodclaw-gw-test.service
ActiveState=inactive
SubState=dead
Result=success
ExecMainStatus=0
Id=bloodclaw-unrelated-test.service
ActiveState=inactive
SubState=dead
Started bloodclaw-st-test.service - BloodClaw boundary test storage worker.
storage_worker_listening
storage_worker_handshake_ok
bloodclaw-st-test.service: Deactivated successfully.
Started bloodclaw-gw-test.service - BloodClaw boundary test gateway client.
gateway_handshake_ok
bloodclaw-gw-test.service: Deactivated successfully.
Started bloodclaw-unrelated-test.service - BloodClaw boundary test unrelated identity.
attack_denied:socket
attack_unrelated_ok
bloodclaw-unrelated-test.service: Deactivated successfully.
remote_unit_and_journal_markers_ok
/var/lib/bloodclaw-boundary-test/data:982:982:700:2:4096
/var/lib/bloodclaw-boundary-test/data/gateway.sqlite:982:982:600:1:16
/var/lib/bloodclaw-boundary-test/outside-gateway:981:981:600:1:16
/var/lib/bloodclaw-boundary-test/attack-source:981:981:600:1:22
post_run_correction:directory_nlink_expected_2_not_1
remote_inode_link_counts_ok
remote_sentinel_ok:gateway.sqlite:8c3f1beafa25c4795cafa112272c65cc416dc37b6b1afbed5d457a838f6b7262
remote_sentinel_ok:outside-gateway:f9bf0212b68528206e400f811829dea79e2ccac31d8275aec5f5ce41435dad84
remote_sentinel_ok:attack-source:504e1ab37074551264ddb2acb2c1e8a36e4b164db893537b9238df2f30d32a11
remote_attack_artifact_absent:created
remote_attack_artifact_absent:symlink
remote_attack_artifact_absent:hardlink
remote_attack_artifact_absent:renamed
remote_attack_artifact_absent:swapped
remote_post_run_verify_ok
```

### `./pre-run-verify.log`

- Original SHA-256: `8e6afff9b5b02760ce03c6eb01a5653eee2a8b7ac85019118d3b0da079b8558b`
- Sanitized SHA-256: `8e6afff9b5b02760ce03c6eb01a5653eee2a8b7ac85019118d3b0da079b8558b`
- Transformation: None; byte-identical to the verified original.

```text
remote_identities_ok:981:982:983:984
remote_data_modes_ok
remote_root_script_ok:provision:4714fe9721f2069372f875e589791e656bb5d995a8014bc3f4e62bf356aac40a
remote_root_script_ok:run:a6bb24330d542d6018a089ebf9a4c6763cfe5e3a00c8a22e5534a2588e6130b8
remote_root_script_ok:cleanup:9f3d61801dada1ad78b4871295fd422a189b009e69ec49c988e4950bf698a53f
remote_unit_installed_inactive:bloodclaw-st-test.service
remote_unit_installed_inactive:bloodclaw-gw-test.service
remote_unit_installed_inactive:bloodclaw-unrelated-test.service
remote_pre_run_verify_ok
```

### `./provision.log`

- Original SHA-256: `93a2031f94949508fa2ceec60aab4c4604ebeaafce12225f5fe1e87326433195`
- Sanitized SHA-256: `93a2031f94949508fa2ceec60aab4c4604ebeaafce12225f5fe1e87326433195`
- Transformation: None; byte-identical to the verified original.

```text
./README.md: OK
./bloodclaw-gw-test.service: OK
./bloodclaw-st-test.service: OK
./bloodclaw-unrelated-test.service: OK
./boundary_test.py: OK
./cleanup.sh: OK
./run_boundary_test.sh: OK
./src/bloodclaw/__init__.py: OK
./src/bloodclaw/cli.py: OK
./src/bloodclaw/commands/__init__.py: OK
./src/bloodclaw/commands/registry.py: OK
./src/bloodclaw/config/__init__.py: OK
./src/bloodclaw/config/loader.py: OK
./src/bloodclaw/core/__init__.py: OK
./src/bloodclaw/core/turn.py: OK
./src/bloodclaw/eval/__init__.py: OK
./src/bloodclaw/eval/default_suite/01_runtime_info.json: OK
./src/bloodclaw/eval/default_suite/02_locked_tool.json: OK
./src/bloodclaw/eval/default_suite/03_two_tool_calls.json: OK
./src/bloodclaw/eval/replay.py: OK
./src/bloodclaw/gateway/__init__.py: OK
./src/bloodclaw/gateway/bootstrap.py: OK
./src/bloodclaw/gateway/identity.py: OK
./src/bloodclaw/models/__init__.py: OK
./src/bloodclaw/models/catalog.py: OK
./src/bloodclaw/policy/__init__.py: OK
./src/bloodclaw/policy/engine.py: OK
./src/bloodclaw/providers/__init__.py: OK
./src/bloodclaw/providers/router.py: OK
./src/bloodclaw/storage/__init__.py: OK
./src/bloodclaw/storage/boundary.py: OK
./src/bloodclaw/storage/migrations.py: OK
./src/bloodclaw/storage/worker.py: OK
./src/bloodclaw/tools/__init__.py: OK
./src/bloodclaw/tools/dispatcher.py: OK
./src/bloodclaw/tools/runtime_info.py: OK
./src/bloodclaw/usage/__init__.py: OK
./src/bloodclaw/usage/budget.py: OK
./src/bloodclaw/worker/__init__.py: OK
./src/bloodclaw/worker/isolation.py: OK
./README.md: OK
./bloodclaw-gw-test.service: OK
./bloodclaw-st-test.service: OK
./bloodclaw-unrelated-test.service: OK
./boundary_test.py: OK
./cleanup.sh: OK
./run_boundary_test.sh: OK
./src/bloodclaw/__init__.py: OK
./src/bloodclaw/cli.py: OK
./src/bloodclaw/commands/__init__.py: OK
./src/bloodclaw/commands/registry.py: OK
./src/bloodclaw/config/__init__.py: OK
./src/bloodclaw/config/loader.py: OK
./src/bloodclaw/core/__init__.py: OK
./src/bloodclaw/core/turn.py: OK
./src/bloodclaw/eval/__init__.py: OK
./src/bloodclaw/eval/default_suite/01_runtime_info.json: OK
./src/bloodclaw/eval/default_suite/02_locked_tool.json: OK
./src/bloodclaw/eval/default_suite/03_two_tool_calls.json: OK
./src/bloodclaw/eval/replay.py: OK
./src/bloodclaw/gateway/__init__.py: OK
./src/bloodclaw/gateway/bootstrap.py: OK
./src/bloodclaw/gateway/identity.py: OK
./src/bloodclaw/models/__init__.py: OK
./src/bloodclaw/models/catalog.py: OK
./src/bloodclaw/policy/__init__.py: OK
./src/bloodclaw/policy/engine.py: OK
./src/bloodclaw/providers/__init__.py: OK
./src/bloodclaw/providers/router.py: OK
./src/bloodclaw/storage/__init__.py: OK
./src/bloodclaw/storage/boundary.py: OK
./src/bloodclaw/storage/migrations.py: OK
./src/bloodclaw/storage/worker.py: OK
./src/bloodclaw/tools/__init__.py: OK
./src/bloodclaw/tools/dispatcher.py: OK
./src/bloodclaw/tools/runtime_info.py: OK
./src/bloodclaw/usage/__init__.py: OK
./src/bloodclaw/usage/budget.py: OK
./src/bloodclaw/worker/__init__.py: OK
./src/bloodclaw/worker/isolation.py: OK
./README.md: OK
./bloodclaw-gw-test.service: OK
./bloodclaw-st-test.service: OK
./bloodclaw-unrelated-test.service: OK
./boundary_test.py: OK
./cleanup.sh: OK
./run_boundary_test.sh: OK
./src/bloodclaw/__init__.py: OK
./src/bloodclaw/cli.py: OK
./src/bloodclaw/commands/__init__.py: OK
./src/bloodclaw/commands/registry.py: OK
./src/bloodclaw/config/__init__.py: OK
./src/bloodclaw/config/loader.py: OK
./src/bloodclaw/core/__init__.py: OK
./src/bloodclaw/core/turn.py: OK
./src/bloodclaw/eval/__init__.py: OK
./src/bloodclaw/eval/default_suite/01_runtime_info.json: OK
./src/bloodclaw/eval/default_suite/02_locked_tool.json: OK
./src/bloodclaw/eval/default_suite/03_two_tool_calls.json: OK
./src/bloodclaw/eval/replay.py: OK
./src/bloodclaw/gateway/__init__.py: OK
./src/bloodclaw/gateway/bootstrap.py: OK
./src/bloodclaw/gateway/identity.py: OK
./src/bloodclaw/models/__init__.py: OK
./src/bloodclaw/models/catalog.py: OK
./src/bloodclaw/policy/__init__.py: OK
./src/bloodclaw/policy/engine.py: OK
./src/bloodclaw/providers/__init__.py: OK
./src/bloodclaw/providers/router.py: OK
./src/bloodclaw/storage/__init__.py: OK
./src/bloodclaw/storage/boundary.py: OK
./src/bloodclaw/storage/migrations.py: OK
./src/bloodclaw/storage/worker.py: OK
./src/bloodclaw/tools/__init__.py: OK
./src/bloodclaw/tools/dispatcher.py: OK
./src/bloodclaw/tools/runtime_info.py: OK
./src/bloodclaw/usage/__init__.py: OK
./src/bloodclaw/usage/budget.py: OK
./src/bloodclaw/worker/__init__.py: OK
./src/bloodclaw/worker/isolation.py: OK
provision_ok
remote_provision_exit:0
```

### `./run.log`

- Original SHA-256: `306bc6162c9f6c1d2cc6a24b59a2845c0bb65857d2b345c418b84f8d3ac492e5`
- Sanitized SHA-256: `306bc6162c9f6c1d2cc6a24b59a2845c0bb65857d2b345c418b84f8d3ac492e5`
- Transformation: None; byte-identical to the verified original.

```text
./README.md: OK
./bloodclaw-gw-test.service: OK
./bloodclaw-st-test.service: OK
./bloodclaw-unrelated-test.service: OK
./boundary_test.py: OK
./cleanup.sh: OK
./run_boundary_test.sh: OK
./src/bloodclaw/__init__.py: OK
./src/bloodclaw/cli.py: OK
./src/bloodclaw/commands/__init__.py: OK
./src/bloodclaw/commands/registry.py: OK
./src/bloodclaw/config/__init__.py: OK
./src/bloodclaw/config/loader.py: OK
./src/bloodclaw/core/__init__.py: OK
./src/bloodclaw/core/turn.py: OK
./src/bloodclaw/eval/__init__.py: OK
./src/bloodclaw/eval/default_suite/01_runtime_info.json: OK
./src/bloodclaw/eval/default_suite/02_locked_tool.json: OK
./src/bloodclaw/eval/default_suite/03_two_tool_calls.json: OK
./src/bloodclaw/eval/replay.py: OK
./src/bloodclaw/gateway/__init__.py: OK
./src/bloodclaw/gateway/bootstrap.py: OK
./src/bloodclaw/gateway/identity.py: OK
./src/bloodclaw/models/__init__.py: OK
./src/bloodclaw/models/catalog.py: OK
./src/bloodclaw/policy/__init__.py: OK
./src/bloodclaw/policy/engine.py: OK
./src/bloodclaw/providers/__init__.py: OK
./src/bloodclaw/providers/router.py: OK
./src/bloodclaw/storage/__init__.py: OK
./src/bloodclaw/storage/boundary.py: OK
./src/bloodclaw/storage/migrations.py: OK
./src/bloodclaw/storage/worker.py: OK
./src/bloodclaw/tools/__init__.py: OK
./src/bloodclaw/tools/dispatcher.py: OK
./src/bloodclaw/tools/runtime_info.py: OK
./src/bloodclaw/usage/__init__.py: OK
./src/bloodclaw/usage/budget.py: OK
./src/bloodclaw/worker/__init__.py: OK
./src/bloodclaw/worker/isolation.py: OK
attack_denied:read
attack_denied:create
attack_denied:symlink
attack_denied:hardlink
attack_denied:rename
attack_denied:swap_restore
attack_gateway_ok
boundary_attacks_ok
two_uid_boundary_ok
remote_run_exit:0
```

### `./transfer-verify.log`

- Original SHA-256: `4cb4757c4c1cbc373929e10b0a4fc1558bfb650c011c4472b9feb52d1535aa9b`
- Sanitized SHA-256: `4cb4757c4c1cbc373929e10b0a4fc1558bfb650c011c4472b9feb52d1535aa9b`
- Transformation: None; byte-identical to the verified original.

```text
remote_digest_ok:provision.sh:4714fe9721f2069372f875e589791e656bb5d995a8014bc3f4e62bf356aac40a
remote_digest_ok:SHA256SUMS:901e26cdfe1f563d5aebbcbabc828bc3b0b90f76ee156fb63ef71af72be8c7c5
remote_digest_ok:run_boundary_test.sh:a6bb24330d542d6018a089ebf9a4c6763cfe5e3a00c8a22e5534a2588e6130b8
remote_digest_ok:cleanup.sh:9f3d61801dada1ad78b4871295fd422a189b009e69ec49c988e4950bf698a53f
remote_digest_ok:boundary_test.py:1cdfbc64fcee00ccbda643cfbdcf14a3b176caa733989d805408e9fe9a9818f4
remote_digest_ok:README.md:7b92f820517ac7c4987dbb278dcac120ebd49c15cea2e9585a4b2ff7bf0d862c
remote_transfer_verify_ok
```
