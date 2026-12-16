# frontend/scripts

Checks for the frontend that are run by hand. Nothing here ships with the app.

- `drive-admin.mjs`: opens the admin users, user detail and invites pages in headless Chrome, clicks through them and
  compares what they show and send. It starts its own `next dev` and a mock API on free local ports, so it needs no
  server, no database and no `.env`. The mock sends exactly the fields foundation-sdk's admin and invites APIs send.

  ```
  cd frontend && npm ci
  CHROME_BIN=/path/to/chrome node scripts/drive-admin.mjs [--shots <dir>]
  ```

  Exit 0 and `N passed, 0 failed` means good. It is not part of the pre-push hook or CI: run it when you change one of
  those pages or `src/components/Pagination.tsx`.
