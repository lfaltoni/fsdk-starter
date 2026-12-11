# FSDK Starter: rules for AI agents working in this app (auto-loaded)

This repo is an **app built on two SDKs**: `foundation-sdk` (Python, imported as `foundation`) and `fsdk-ts`
(TypeScript). Other apps use the same SDKs. They are dependencies, not part of this project.

## The SDKs are installed dependencies

- **Never copy, patch, fork or vendor SDK source into this repo**, and never symlink an SDK checkout in. Not "just for
  now", not to fix a bug. `tools/no_sdk_source.py` refuses it on push (`.githooks/pre-push`).
- **Never edit an installed SDK** (`site-packages/foundation/...`, `node_modules/fsdk-ts/...`, or an editable install
  pointing at an SDK checkout). The change would vanish on the next install, and this app would quietly stop matching
  every other app on the SDK.
- **If the SDK lacks something or has a bug: stop and ask the SDK maintainer.** Say what you need and why. Meanwhile,
  build the app-specific part in this repo (below) behind a thin interface, so it can move into the SDK later.
- To change which SDK version this app uses, change its pin (`server/requirements.txt`, `frontend/package.json`) and
  run the app's tests. Read the SDK's `CHANGELOG.md` and any consumer notice for that version first.

## Where app code goes

- Backend: `server/` (`app.py` wires every SDK domain; app features go in new modules beside it, models -> service ->
  API, as the SDK's own domains are built).
- Frontend: `frontend/src/` (pages in `app/`, using `fsdk-ts` hooks and API clients).
- Tests: `server/tests/` (pytest; they never read `server/.env`: `conftest.py` sets `FOUNDATION_SKIP_DOTENV=1`).

## Before calling a change done

- `cd server && python -m pytest tests` green. The pre-push hook runs them too and refuses the push when they fail
  (interpreter: `server/.venv`, else `$STARTER_TEST_PYTHON`, else `python3`; a deliberate skip is
  `STARTER_SKIP_SERVER_TESTS=<reason>`).
- `cd frontend && npm run build` green when the frontend changed. The pre-push hook type-checks the frontend
  (`frontend/node_modules/.bin/tsc`, so `cd frontend && npm ci` once; a deliberate skip is
  `STARTER_SKIP_FRONTEND_CHECKS=<reason>`) and runs `tools/sdk_pins.py`: fsdk-ts must stay pinned to a full git sha.
- CI (`.github/workflows/test.yml`) runs the same checks plus the build; its server job needs the repo secret
  `FSDK_READ_TOKEN` (foundation-sdk is private) and tests against the `FSDK_REF` sha in that file.
- This repo is **public**: the pre-push hook refuses private hosts, IPs, home paths and keys
  (`tools/public_denylist.py`). Never commit `server/.env`.
