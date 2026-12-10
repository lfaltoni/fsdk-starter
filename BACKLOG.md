# fsdk-starter — Backlog

## FSDK-DISTRIBUTION — make this the template friends build on (owner, 2026-10-15; research done, NOT scheduled)

This is the starter half of **FSDK-DISTRIBUTION**. The full research and work packages are in `foundation-sdk/BACKLOG.md`.

Drift risk today: its README tells people to `pip install -e` the SDK, so an AI agent working here sees SDK code as editable project files. (The old symlinks of `foundation-sdk` and `fsdk-ts` into the repo are gone; checked 2026-12-10.)

To do:
- Depend on **pinned releases** of foundation-sdk and fsdk-ts, and remove the symlinks and path installs.
- Ship a consumer `CLAUDE.md` (AI rules): the SDK packages are installed dependencies. Never copy, patch or vendor them. Build features in `server/` and `frontend/`. If the SDK lacks something, stop and ask the maintainer. **DONE 2026-12-10** (`CLAUDE.md`).
- Add a check that fails if SDK source code appears in the repo. **DONE 2026-12-10** (`tools/no_sdk_source.py`, run by `.githooks/pre-push`; test `tools/tests/test_no_sdk_source.py`).
- Document the upgrade flow: bump the version, run the DB upgrade, run the smoke test.

Prompt: `~/GitHub/Projects/prompts/fsdk-distribution-planner.md`.

## ENABLE_BILLING=true has no BillingService (found 2026-10-31, FSDK-BOOT fix)

`server/app.py` registers `billing_blp` when `ENABLE_BILLING=true` but never attaches `app.billing_service`, so every billing endpoint raises AttributeError. Wire a `BillingService` (Stripe provider when `STRIPE_SECRET_KEY` is set) and declare `app.config['BILLING_PASSTHROUGH']` the way BlogMachine's `config.py` does before anyone turns billing on.
