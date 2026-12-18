# Seven-day development plan

Reconstructed from the README on 2026-12-18. Use [Feature status](FEATURE_STATUS.md) for current results. Prioritize a small agency's path from a new or imported lead to its next proposal follow-up.

1. **Local setup.** Start a sample and blank workspace. Check sessions and clean startup. Arrange the walkthrough separately.
2. **Workspace access.** Verify invitations, member restrictions and data separation with independent sessions. Repeat with two profiles before the demo.
3. **Proposal workflow.** Track multiple actions under one deal owner. Mark tasks complete or reopen them. Keep each deal's amount in the pipeline exactly once. Hide closed work from the queue and retain it for reopening.
4. **Import rehearsal.** Use the supplied leads.csv and a second synthetic CSV with unfamiliar headers, invalid dates and duplicates. Check each row's outcome, cancellation, conflicts between preview and import, and the exported fields. Prioritize mapping unfamiliar columns if they block onboarding.
5. **Usability.** Observe a blank start and an import without coaching. Record time to first scheduled follow-up and friction points.
6. **Recovery.** Repeat the suite and run the app on a private copy of a stopped test database. Compare counts, ownership and task status after restart. Resolve any isolation failure before proceeding.
7. **Demo.** Walk through the two journeys with fictional data. Gather adoption blockers and willingness to pay. Keep public deployment outside the local pilot.

## Current handoff

Local engineering checks through recovery passed on 2026-12-18. Use the [pilot guide](PILOT_GUIDE.md) for the two observed trials and guided walkthrough. Record the actual outcomes before deciding whether to expand the pilot.

## Additional sales milestone

The monthly follow-up calendar is complete. The browser suite exercises the same tasks through the agenda, date navigation and deal editor. User observation remains pending.

## Sales reporting milestone

Reports are available to owners and members. Check closed outcomes against known amounts, filter by owner and month, and verify that reopening a win removes it from the chart. Confirm an undated CSV win only appears in the trend after adding a date.

## Workspace settings milestone

Implemented owner-managed settings. Rehearse a stage rename with an existing deal, add a referral field and import a CSV using that field. Confirm a member can edit contact values and cannot change the workspace settings. The two live user trials remain pending.

## Account access milestone

Use a disposable account in two browser profiles. Confirm other-session sign-out, change the password, generate a recovery code and use it once. Verify that the previous password, previous sessions and used code no longer work. No real participant accounts are needed for automated checks.

## Customer management milestone

Create a company without a contact. Link a contact, create two deals, change one stage and confirm independent values and follow-ups. Record a meeting and reopen the timeline from the company. Verify distinct contact totals and check that another workspace cannot read the history. The migration test uses populated synthetic legacy records.

## Customer email milestone

Save and review a draft, download its EML file, then verify that changing a contact address blocks submission of the old version. The test suite uses an in-memory SMTP capture server on loopback. Confirm that rejected and interrupted submissions remain distinguishable and that resubmitting the same version fails. Never use live customer addresses for the pilot.

## Document milestone

Create a quotation with several lines and verify the total against its PDF. Mark it shared, record acceptance and check customer history. Verify that the deal is unaffected. Attach and remove a fictional brief. Pilot user trials remain pending.

## Billing milestone

Issue an invoice from an accepted quotation, verify its PDF, record a partial payment and settle the balance. Check the register, payment date grouping, corrections and overdue totals. Confirm member and cross-workspace restrictions. This milestone covers manual records only.

## Repeatable checks

From the project directory with the Python environment activated, run the following commands. Node and Playwright are optional development dependencies for the browser checks only.

```sh
python -m unittest -v
node --check web/app.js
npm install --no-save --no-package-lock playwright@1.66.1
npx playwright install chromium
node tests/proposal.cjs
```

For an installed Chrome executable, set CHROME to its path and skip the Chromium download. Set PYTHON to the virtual environment interpreter if it is not active. Both suites start a temporary server and use isolated data.

## Local operations milestone · 2026-12-19

Completed after billing. Stage automation, in-app reminders, team permissions, installation oversight and verified local recovery are available. Next engineering work covers advanced import mapping and onboarding, then dashboard customization. Observe two independent pilot users and record walkthrough feedback. Public hosting and deployment safeguards remain separate work.
