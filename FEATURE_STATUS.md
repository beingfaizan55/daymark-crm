# Daymark pilot progress

Updated 2026-12-19. The original tracker and master specification were unavailable. This reconstruction uses the README, source code and tests. Day numbers refer to the README schedule.

| Milestone | Status | Evidence or remaining work |
|---|---|---|
| Local pilot baseline | Verified | Five original tests passed before changes. Blank workspaces, sample records, sessions, CSV import and export are covered. |
| Team access | Verified in API and browser tests | Separate sessions covered workspace isolation and role restrictions. Independent owner and member browser contexts exercised invitation, reassignment and filters. |
| Day 3 proposal workflow | Implemented and tested | Create a lead, move to Proposal, complete one of two follow-ups, close as Won and reopen. Browser checks passed at 1366 and 390 pixels. API tests also cover Lost, legacy data and invalid tasks. |
| Day 4 import rehearsal | Passed | Two CSV fixtures, cancellation, custom headers, rejected rows, preview conflicts, export comparison and browser download. |
| Day 5 user observation | Pending participants | Two trial prompts and a timing sheet are in the [pilot guide](PILOT_GUIDE.md). |
| Day 6 recovery | Passed on synthetic data | Stopped the test server, copied SQLite, restarted on the copy and verified manual and imported records, task states, ownership, logs, sign-in, editing and isolation. |
| Day 7 guided demonstration | Ready for rehearsal | Local workflows tested. Live demonstration and customer feedback are pending. |

## Homepage

Home, Product, Features and FAQ are anchors on one continuously scrollable page. Navigation preserves the selected tour and expanded answers. Direct links, reload and browser history work on desktop and mobile.

The signed-out homepage includes a sample follow-up list, pipeline and billing preview. Returning users go directly to the workspace. Use #home to view the homepage while signed in.

## Portal usability

Workspace search, keyboard navigation, mobile page selection, responsive contacts and pipeline distribution are implemented. Checked landing page and overview widths at 320, 390, 940 and 1366 pixels with fictional data. User observation remains pending.

## Additional sales features

**Calendar implemented.** Monthly counts, daily agenda, scheduling, editing and owner filtering passed desktop and mobile-width checks. The calendar uses the existing follow-ups. External calendar synchronization remains outside the pilot.

**Sales reports implemented.** Owner and date filters, conversion, win rate, average win, monthly won value, team totals and editable outcomes. Undated outcomes remain visible for backfill. Figures use current deal values, stages and owners.

**Workspace settings implemented.** Owners can change the business name, currency before deals exist, pipeline order, stage labels and typed contact fields. Browser checks cover existing deal migration, custom search and import at both widths. Integration tests cover member restrictions, isolation, validation, rename preservation and CSV export.

## Account access

Password changes, single-use recovery codes, code replacement and revocation, active session counts and sign-out of other sessions are implemented. Setup requires a known password. Account recovery by email and external identity verification remain out of scope.

## Companies, multiple deals and customer history

Implemented independent company records, contact linking, multiple titled deals, distinct contact totals and conversion, and customer interaction history. Tested migration, cross-workspace access restrictions, sibling version conflicts, shared details, linked deletion rules and both browser widths. Repeated-email imports still skip duplicates.

## Customer email

Private owner drafts, edit and discard, EML download, optional SMTP confirmation, status and accepted-submission history are implemented. Loopback SMTP tests cover acceptance, rejection and interrupted responses. No external provider is configured or tested. Pilot user observations and the live demo are still pending.

## Documents and quotations

Implemented deal-linked proposals and quotations, multi-line pricing, validity dates, manual status tracking, PDF generation, library search and PDF/TXT attachments. Browser checks covered quote editing, PDF download, acceptance and attachment upload and deletion at both widths. Visual inspection covered one- and three-page PDF outputs. No signature, automated sending or payment workflow is included.

## Billing

Owner-only invoice issuance, accepted document conversion, invoice PDFs, partial and full manual payment tracking, reversals, voids, overdue balances, monthly totals and CSV register exports are implemented. Payment processing, tax calculations and bank integration remain outside this pilot.

## Pilot operations · 2026-12-19

| Area | Status | Scope |
|---|---|---|
| Follow-ups | Implemented and tested | Per-stage tasks, duplicate suppression, advance notice, personal snooze and reset. In-app only. |
| Access | Implemented and tested | Manager, Viewer, suspension, selective grants, session revocation and an installation dashboard restricted to designated owners. |
| Recovery | Implemented and tested | Daily and manual local snapshots, integrity checks and non-overwriting recovery with transient credentials cleared. Off-device storage is pending. |

## Verification

All 32 Python integration tests passed. Both browser widths passed in headless Chrome. Checks include page and dialog overflow, pipeline totals, date and owner filtering, completion persistence across reload and removal from the open queue. These checks cover selected workflows. The full 26-module backlog remains in the README.
