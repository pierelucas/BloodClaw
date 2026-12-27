# Live test opt-in contract

Live tests are disabled in the default test run and in CI. Run them only by
explicit opt-in with `pytest -m live` after reviewing the individual test.

- Use only dedicated synthetic accounts and credentials supplied through
  `BLOODCLAW_TEST_*` environment variables.
- Never use operator configuration, production accounts, real personal data,
  or paid calls without separate explicit permission.
- Use dedicated test accounts and reversible synthetic data. Require explicit
  permission for irreversible effects.
- Phase 1 intentionally contains no live test cases. The directory and this
  contract are structural evidence only, not a live-validation claim.
- For this intentionally empty suite, pytest's standard exit 5 (`no tests ran`)
  is the accepted not-executed result for Phase 1. It is not a passing live
  validation. Do not add a placeholder test or weaken the command to hide it.
