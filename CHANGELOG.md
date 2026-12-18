# Changelog

## 2026-12-19 · Homepage navigation

- Restored a single scrolling homepage. Sticky navigation moves to Product, Features or FAQ without removing any sections. Added scroll tracking and reduced-motion support. Signed-in visitors can open Overview or Pipeline directly.

## 2026-12-19 · Portal and homepage design

- Added a locally drawn coastal illustration, interactive sales examples and pilot FAQ.
- Grouped portal navigation and added a mobile page picker, keyboard search, overview chart and compact contact cards.
- Extended browser tests for search, navigation, responsive contacts and the overview.

## 2026-12-19 · Homepage

- Added a responsive introduction, interactive product preview, demo access, workspace creation and team sign-in links.

## 2026-12-19 · Pilot operations

- Added stage-triggered follow-ups, personal reminders and snoozes.
- Added Manager, Viewer and Suspended roles, individual Member grants and a host-designated Admin dashboard.
- Added rotating daily backups, manual snapshots and verified recovery to a new file.
- Extended integration tests and desktop and mobile walkthroughs.

## 2026-12-19 · Billing

- Added owner-only invoices from deal line items or accepted proposals and quotations.
- Added payment records, reversals with reasons, overdue and outstanding totals, monthly summaries and voiding.
- Added PDF invoices and a CSV register. Retained deals with invoice history.

## 2026-12-18 · Documents and quotations

- Added per-deal proposals, quotations, PDF and text uploads, search and status filters.
- Added PDF generation, server-calculated totals, draft editing, expiration checks and manual outcome tracking.
- Updated the launcher to install ReportLab. Protected deals with linked documents from deletion.

## 2026-12-18 · Customer email

- Added private drafts under customer history with review, editing, EML download and discard.
- Added optional owner-bound SMTP submission with explicit confirmation and recipient checks.
- Recorded acceptance in the customer timeline and separated failed submissions from unknown outcomes.

## 2026-12-18 · Customer management

- Separated companies, contacts and deals with a transactional database upgrade.
- Added multiple opportunities per contact, company search, linked contacts and a customer timeline with calls, meetings, email records and notes.
- Counted distinct contacts for lead conversion and the overview. Added Deal title to CSV and retained duplicate email checks.

## 2026-12-18 · Account access

- Added Account for password changes, single-use recovery code management and signing out other sessions.
- Added a Forgot password form that requires a previously generated code. Successful changes and resets end all sessions for that member.
- Extended API and browser coverage using temporary test accounts.

## 2026-12-18 · Workspace settings

- Added owner controls for business details, currency before the first deal, intermediate stages and additional contact fields.
- Preserved values across label changes, protected populated stages and fields, and added configuration revision checks.
- Updated the pipeline, overview, search, CSV previews and exports to use the active configuration.

## 2026-12-18 · Sales reports

- Added owner and period selection, monthly won value, lead conversion, win rate, average win, team performance and editable closed deals.
- Added an optional Close date column to imports and exports. Preserved unknown historical dates and added a way to fill them in.
- Fixed mobile navigation tabs shrinking as the menu grew.

## 2026-12-18 · Follow-up calendar

- Added a month view and daily agenda with owner filters, overdue counts and navigation to undated tasks.
- Added scheduling for existing open deals and editing from the agenda.
- Tested leap day, year rollover, rescheduling, completion and owner filters at two viewport widths.

## 2026-12-18 · Import and pilot readiness

- Added CSV column matching, explicit cancellation and a skipped-row view with original values. Distinguished workspace duplicates from repeated addresses in the file.
- Added UTF-8 and byte-limit checks, invalidated obsolete previews and verified atomic rejection after a competing edit.
- Added a second fictional CSV, export comparison, two-profile team checks and recovery from a stopped database copy.
- Added a facilitator guide and updated progress. Real participant trials remain open.

## 2026-12-18 · Proposal follow-ups

- Added multiple follow-ups, completion and reopening in the contact editor. Selecting a queue row focuses its matching action.
- Added owner and date filters, including unassigned deals and undated work. Overview counts pending actions separately from deal values.
- Preserved existing SQLite records, CSV headers and the first pending action for older clients.
- Enforced the documented YYYY-MM-DD date format and fixed the owner dropdown so Everyone and Unassigned are distinct.
- Added four API tests and a desktop and mobile browser regression script. Created the development plan, status tracker and architecture notes from the available README and code.

## Supplied baseline

The original archive contained a FastAPI and SQLite local pilot, browser UI, demo data, CSV example and five integration tests. No prior changelog was included.
