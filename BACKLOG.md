# fsdk-starter — Backlog

## FSDK-DISTRIBUTION — make this the template friends build on (owner, 2026-10-15; research done, NOT scheduled)

This is the starter half of **FSDK-DISTRIBUTION**. The full research and work packages are in `foundation-sdk/BACKLOG.md`.

Drift risk today: its README tells people to `pip install -e` the SDK, so an AI agent working here sees SDK code as editable project files. (The old symlinks of `foundation-sdk` and `fsdk-ts` into the repo are gone; checked 2026-12-10.)

To do:
- Depend on **pinned releases** of foundation-sdk and fsdk-ts, and remove the symlinks and path installs. **fsdk-ts PART DONE
  2026-12-11**: the frontend takes it as a git dependency pinned to a sha (Leo's pick, [T:fsdk-gate-gaps-1-4]),
  enforced by `tools/sdk_pins.py`. Still open: the server's foundation-sdk is a path/editable install (`scripts/setup.sh`);
  CI pins it by `FSDK_REF` but needs Leo's read-only PAT secret `FSDK_READ_TOKEN`; a real release pin waits on DIST-PLAN.
- Ship a consumer `CLAUDE.md` (AI rules): the SDK packages are installed dependencies. Never copy, patch or vendor them. Build features in `server/` and `frontend/`. If the SDK lacks something, stop and ask the maintainer. **DONE 2026-12-10** (`CLAUDE.md`).
- Add a check that fails if SDK source code appears in the repo. **DONE 2026-12-10** (`tools/no_sdk_source.py`, run by `.githooks/pre-push`; test `tools/tests/test_no_sdk_source.py`).
- Document the upgrade flow: bump the version, run the DB upgrade, run the smoke test.

Prompt: `~/GitHub/Projects/prompts/fsdk-distribution-planner.md`.

## ENABLE_BILLING=true has no BillingService (found 2026-10-31, FSDK-BOOT fix) — PART DONE 2026-12-02

**2026-12-02 (279f395):** the silent 500s are gone: the flag without `app.billing_service` now refuses the boot with a message, and the tenancy passthrough is no longer attached when billing is on (tests: server/tests/test_billing_enabled.py). **Still open, owner's call:** the actual wiring below needs a payment provider and a subscription model; the only model wired today (`TenantSubscription`) is per team while the billing routes are per user (`owner_id_getter=current_user.user_id`).

`server/app.py` registers `billing_blp` when `ENABLE_BILLING=true` but never attaches `app.billing_service`, so every billing endpoint raises AttributeError. Wire a `BillingService` (Stripe provider when `STRIPE_SECRET_KEY` is set) and declare `app.config['BILLING_PASSTHROUGH']` the way BlogMachine's `config.py` does before anyone turns billing on.
