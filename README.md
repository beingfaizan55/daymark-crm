# Daymark | Seven-day CRM pilot

**Goal** — A team in any industry can start from scratch or preview an import, assign responsibility for a proposal and find its next follow-up. Use fictional data only. This is a single-computer prototype.

[Progress tracker](FEATURE_STATUS.md) · [Development plan](DEVELOPMENT_PLAN.md) · [Architecture](ARCHITECTURE.md) · [Changelog](CHANGELOG.md) · [Pilot guide](PILOT_GUIDE.md)

## Phase 4 · Shared inbox

Open **Inbox** to manage team conversations, log calls, link enquiries to leads, mention teammates and schedule follow-ups. Owners can configure shared reply templates and review channel setup. Use dedicated team accounts only. Everyone in the workspace can read imported messages. See the [inbox and channel guide](INBOX.md) for setup, limitations and testing. Existing PostgreSQL deployments must apply `inbox.sql` before upgrading.

## Phase 3 · Dynamic workflow automation

Owners can open **Workflows → New workflow** or start from a template for any lead pipeline. No rules are activated automatically. For example, select **Buyer** in a real estate workspace, choose **Lead created**, add **Budget → At least → 10000**, and choose High priority, a same-day follow-up and an alert to the assignee. Add an optional Else action for smaller or missing budgets. Save and create a test buyer, then review **Run history**, **Lead activity** and the recipient's **Reminders**.

- Each workspace supports 50 workflows. Choose creation, entry into another open stage, first meeting the qualification threshold (including on creation), an interaction logged on the lead, or inactivity. Lost and converted leads are excluded. Requalifying after dropping below the threshold triggers qualification again.
- Match all or any of up to eight conditions on stage, source, priority, estimated value, score or type-specific fields. Empty and hidden fields fail a comparison. With no conditions, the Then branch always runs.
- Each branch can assign a team member, use round robin, clear assignment, change priority, replace the current follow-up and send an in-app alert. Assignment runs before alert delivery. If the recipient is unavailable the branch fails without partial changes. Automatic actions do not trigger other events. Workflows evaluate in creation order and can override earlier changes, including a manual assignment or follow-up.
- Inactivity is measured from the latest lead save, logged interaction or rule activation, whichever is later. The server checks roughly every minute, including after a restart. Existing open leads are eligible. Each timer runs once per idle period, including skipped and failed runs. Editing or resuming a workflow restarts its timer. A timer update may require refreshing a lead that was open for editing.
- Review the last 100 evaluations per workspace and up to 100 pending alerts per recipient. Pause or delete a rule to stop future runs. Previous changes remain. Alerts appear in Daymark only. Deal-stage tasks remain under **Reminders**.

Workflow settings, execution history and alerts use the existing tenant-scoped automation table on both databases. No new schema migration is required for installations with lead support.

## Lead management and multiple pipelines

Open **Pipeline** to switch between **Deals** and the pipeline for each lead type. Workspace owners can choose **+ New lead pipeline…** in the selector to create a lead type and define its stages, fields and conversion rules. Use the plus button in an open stage to add a record there. Drag a card or use its stage menu to move it. Choosing **Converted** opens the conversion form for a qualified lead.

1. Open **Leads → New lead**. Pick a type to load its form and stages. New contacts require a name and email. If the email matches an existing contact, select that contact to add a separate enquiry. The name and email stay shared. Phone, WhatsApp, requirements, priority, estimated value and follow-up belong to the enquiry.
2. For an example, choose Real estate when creating a workspace. Create a Buyer lead, set Payment to Financing and enter the down payment. Selecting Cash hides that question. Add a Tenant lead for the same contact. Open **Contacts → History** to see both.
3. Switch between **List** and **Board**. Filter by pipeline, owner, search term or status. Drag a card or edit its stage in the form. Lost leads can be reopened. Each lead has an activity history and one current next action. Add interactions with **Log interaction**. These entries record past activity and do not send messages.
4. Complete enough visible fields to reach the qualification score, save, reopen and choose **Convert lead**. Confirm creation of a new deal or a module record. Matching module fields are suggested by label and type. A converted lead is retained with its history and cannot convert twice. Deal conversion carries the estimate, owner, notes and next action. Module conversion uses the first stage and requires edit access to that module.
5. Check **Follow-ups**, **Calendar**, **Reminders** and **Reports**. Conversion means that an enquiry created a destination record. Deal wins are tracked separately.

Owners can open **Leads → Lead settings** to add types and edit forms. Each type has one named pipeline with up to ten open stages, plus Converted and Lost. Configure sources, initial follow-up, automatic assignment and destination. Choose round robin to rotate through active owners, managers and members. A manual assignee overrides the automatic rule. Viewers have read-only access. The team shares leads across the workspace.

Add up to 20 fields per type. Text, number, currency, date, time and choice fields are supported. Specify a point value for a completed answer, optionally limited to an exact match. A conditional field uses an earlier choice and a matching option. Hidden answers are excluded on save. New rules apply to open leads. Check that your threshold can be reached with the combinations of choices you allow.

Existing workspaces get presets on next access. The 26 industries and the custom business option have 57 starter types in total. If a suggested module is disabled at setup, its type defaults to deal conversion. Owners can change the destination later. Existing deals and the CSV deal import keep their previous behavior. Lead-only records are excluded from deal CSV exports. Use a database backup for complete recovery.

## Phase 2 · Industry dashboards and modules

New owners choose which modules to enable during industry setup. Select **Go to team invitations after setup** to open Team and generate a one-time invitation. Existing workspaces start with the modules for their saved industry. **Settings** changes preserve configured modules and add suggestions for a new industry in the disabled state.

- Open **Overview** to see module counts, status breakdowns, selected totals and recent updates. Use the plus button on a card to create a record. Open a module to filter by stage, search or edit. Ctrl+K or Cmd+K also finds module names and records.
- Owners can use **Modules → New module** or **Configure** to change the name, workflow, visibility and permissions. The up and down buttons set sidebar and dashboard order. Disabling a module keeps the records. Re-enable it to restore access.
- Every record has a name, stage, optional CRM contact and notes. Add up to 12 required or optional text, number, currency, date or time fields. Existing types are fixed. Clear stored values before removing a field and move records before deleting a stage. Currency is locked while deals or module records exist.
- Managers and members can have edit, view or no access. Viewers can have view or no access. Only owners can delete records. Roles apply to an entire module. Changes take effect on the next request.
- **Calendar → Everyone** shows dates from all visible modules alongside follow-ups. **Reminders** includes dates from today through the configured advance window. Dates include all statuses and refresh on navigation. These are in-app notices.
- The industry presets are configurable records and dashboards. They do not process point-of-sale payments, automatically reconcile inventory or provide regulated medical systems.

## Phase 1

The default launcher keeps the local SQLite database. For PostgreSQL installation, SQLite import, administrator access, test automation and HTTPS staging, see the [deployment guide](POSTGRES.md).

## Start

1. Unzip the whole project and open a terminal in the folder containing this document.
2. Use Python 3.11 or later with venv and pip. The latest local checks used Python 3.14. Run `python start.py` (on Linux or macOS you may need `python3 start.py`). This creates a .venv beside the source and installs dependencies from your Python package index on the first run. Internet access is needed for installation.
3. Open http://127.0.0.1:8000 if your browser does not open. Keep the terminal running. Stop with Ctrl+C.

For manual setup in an existing virtual environment, run `python -m pip install -r requirements.txt` then `python main.py`. Run tests with `python -m unittest -v` from that environment. Tests use a separate temporary database.

## Choose an industry

Create a workspace and choose your industry after sign-in. Each workspace is a separate tenant with its own records, members, settings and sales pipeline. Owners can preview the starting stages and deal field, or select **Other · Enter your own** for a custom industry. An unfinished setup resumes on the next sign-in. Invited users join their team’s existing workspace. Each email belongs to one workspace.

Owners upgrading an existing workspace confirm the industry once. Their stages, fields, deals and automations stay intact. Change the industry name later in **Settings**. For workspaces without deals or automation rules, **Load industry stages and field** previews replacement defaults before saving. Custom industries start with Qualified, Offer and a Category field.

This remains a local pilot. Use fictional data and keep sensitive or regulated records out of the pilot.

## Getting around

Use the homepage tour to preview follow-ups, pipeline and billing with fictional examples. Choose **Try the demo** to work with editable sample records. Sign in to return to your own overview.

Press Ctrl+K or Cmd+K to search contacts, emails, deal titles, companies and pages in your workspace. Use arrow keys and Enter to select a result or Escape to close. On a phone, tap the menu beside Daymark for all pages. The overview chart shows the number of open deals per stage. The legend includes their values.

## Five-minute demo

1. On the [homepage](http://127.0.0.1:8000/#home), select **Try the demo** to create a fresh local demo with ten fictional deals. Signing out of this demo ends access to it. Use **Create workspace** for a reusable account with a fictional email address and an unrelated test password.
2. In **Overview**, open an overdue proposal. Select **Add follow-up**, enter a second action and date, and save. In **Follow-ups**, filter by **My deals** and **Overdue**. Open the first action, check **Done**, and save. The next pending action now appears on the contact. Uncheck **Done** to reopen a task.
3. In **Pipeline**, move a card by dragging it or edit its stage. Won and lost items leave the open queue.
4. In the marketing template, go to **Import** and select the supplied leads.csv. Expect two accepted records and two skipped rows. Inspect the row reasons. Leaving without confirming should change nothing. After confirming, search Contacts and export a CSV.
5. In **Team**, generate a single-use invitation. On the same computer, use a separate browser profile to join with the code. Invite codes last 24 hours. Members can read and edit all workspace records. Owners can grant invitation, CSV import and export rights separately. Deletion stays owner-only. Reload after another person edits records.
6. Create a separate, blank workspace. Verify that its dashboard is empty. Add a first lead using a different template.

## Companies and repeat business

- Open **Companies** to save a company independently with a phone number, website and notes. Select the company and choose **Add contact**. Typing a company name in a contact form also creates or links the company. Names match without regard to case within your workspace.
- In **Contacts**, select **History** on a row to see all of that person's deals and interactions. Select **Add deal** and give the new opportunity a title. Each deal has its own owner, value, stage, template detail, notes and follow-ups. Name, email, company and extra contact fields are shared.
- Choose **Log an interaction** to record a call, meeting, email or note. This records a past interaction locally. No message is sent. The timeline also shows recorded deal changes. Older records start with a migration entry.
- Owners may delete an unlinked company or an individual deal. Deleting the final deal preserves a contact linked to a lead. Otherwise it deletes that contact and history after confirmation. The company remains.
- Before upgrading another installation, stop Daymark and privately copy pilot.sqlite3. This version upgrades the database on startup. Keep the previous version with its original database if you need to roll back.

## Invoices and payment records

Owners can open **Billing → New invoice** to choose a customer and deal. Add dates, priced lines and optional terms. Alternatively, open an accepted proposal or quotation in **Documents** and select **Create invoice**. Conversion copies the accepted content and customer details. Only one non-void invoice can be issued from each accepted document.

- Issuing locks the invoice. Download the PDF to see the original total, recorded payments and outstanding balance. Issuing and downloading do not send email or move money.
- Use **Record payment** only for amounts already received. Enter the date, amount, method and an optional reference. Do not store payment credentials. The pilot does not process payments or issue refunds.
- Unpaid and partially paid invoices become overdue the day after their due date. The outstanding total includes overdue balances. Overdue is a subset of outstanding.
- **Reverse** corrects a recorded payment while retaining the original entry and reason. Void incorrect invoices only after reversing any payments. Invoices and linked deals are retained for history.
- Billing totals cover the entire workspace. Search and status filters narrow the invoice list. Monthly totals use issue date for invoices and receipt date for payments, excluding voids and reversed entries. **Export CSV** downloads the full invoice register. Sales reports continue to use estimated deal values independently.
- This is a local pilot for fictional records. It does not calculate tax, perform accounting or verify compliance with local invoicing requirements.

## Proposals, quotations and files

Open **Documents** and select **New document**. Choose a customer and deal, enter a title, scope and terms, then add up to 50 lines. Quantities are positive whole numbers. Prices use the workspace currency with up to two decimal places. Save a draft, then choose **Download PDF**. A sample is in output/pdf.

- Drafts can be edited. Saving captures the current business and customer details. Mark a document **Shared** only after sharing it yourself. Sharing locks the content. Record the outcome as Accepted, Declined or Withdrawn. These actions do not send a message, apply an electronic signature or change the deal stage.
- A draft or shared document past its validity date appears as Expired. Expired documents cannot be shared or accepted. Edit an expired draft to extend its validity, or withdraw an expired shared version and prepare another.
- Search the library by customer, company, number or title and filter by status. **Contacts → History → Documents** lists documents for all of a contact's deals.
- **Upload file** supports a PDF or UTF-8 TXT file up to 3 MB. Only upload trusted files. Attachments are not scanned for malware. All workspace members can access documents. Only owners may delete drafts and uploaded files. Shared documents are retained. A deal with attached documents cannot be deleted.
- Documents and files live in the SQLite database and are not included in contact exports. ReportLab generates PDFs locally. DejaVu Sans is used when installed in the standard Linux font folder, with Helvetica as a fallback. Check glyph coverage before sharing non-Latin text.

## Customer email

Open **Contacts → History → Customer email** as an owner. Compose a plain-text message for that contact and select **Save draft**. Review it, edit it, discard it or download an unsent **.eml** file for your own mail app. Saving and downloading do not contact an email provider. A change to the contact email requires reviewing and saving the draft again.

SMTP submission is off by default. For the pilot, use a test mailbox or a local capture server that cannot relay messages. Configure these environment variables on the Daymark server before starting it. Keep credentials out of the source tree, exported files and chat.

| Variable | Meaning |
|---|---|
| DAYMARK_MAIL_OWNER | Existing owner's exact lowercase sign-in email |
| DAYMARK_MAIL_FROM | Sender address accepted by the test server |
| DAYMARK_SMTP_HOST | Test mail server hostname |
| DAYMARK_SMTP_MODE | starttls (default), ssl, or local for an isolated capture server on 127.0.0.1 |
| DAYMARK_SMTP_PORT | Port number, default 587 for STARTTLS or 465 for implicit TLS |
| DAYMARK_SMTP_USER | SMTP username for TLS modes |
| DAYMARK_SMTP_PASSWORD | SMTP credential for TLS modes |

Only the configured owner sees the submission button. Verify the recipient and sender before confirming. **Accepted** means the server accepted the message. It does not prove inbox delivery. **Failed** allows a manual retry. **Unknown** means the connection ended without confirmation or the process restarted during submission. Check the server before composing another message to avoid duplicates.

Only the owner who wrote a draft can access its content through the app. The shared customer timeline shows the subject and recipient of accepted submissions. SQLite stores message content locally. Deleting the final deal removes the contact's messages and history. There is no inbox sync, automated follow-up sending or tracking of replies.

## Reminders and team access

Open **Reminders** for overdue and upcoming tasks on your open deals. Owners also see unassigned deals. The default notice period is one day. The visible app checks for updates each minute. A snooze lasts until the next server calendar day. Closing a deal hides reminders until it reopens.

Owners can set 0–30 days of notice and one task per open stage, due 0–365 days after entry. Leave a step blank to disable it. New deals and stage changes trigger these rules. Imports and settings edits leave existing tasks untouched. The rule skips a matching unfinished step or a full list of 100 tasks. No automatic emails are sent.

Under **Team**, owners can change roles and add individual invite, import or export rights to Members. Managers have all three. Only owners can invite managers, change roles, delete records or manage billing and settings. Viewers can read records and download shared documents. Suspended accounts cannot sign in. Access changes revoke that person's sessions and unused invitations. Reassign any existing deals manually.

## Local administration and recovery

Run commands from the project directory with the environment activated. Substitute the existing owner's email and actual backup path.

```sh
python operations.py designate owner@example.test
python operations.py backup
python operations.py restore "private-backups/pilot.sqlite3/SNAPSHOT.sqlite3" recovered.sqlite3
python operations.py revoke owner@example.test
```

Refresh to see **Admin** after designation. It shows workspace names, industries, counts and access changes. Search for a workspace and confirm your administrator password to suspend or reactivate it. Suspension signs everyone in the target workspace out and revokes invitations. Administrator workspaces are protected. SQLite installations also list backups and create manual snapshots. There is no web restore or database download. For a custom database use DAYMARK_DB or pass --db PATH before the command.

The server takes a daily snapshot while running, checking on startup and every 15 minutes. Seven automatic snapshots are retained per database. Manual copies remain until deleted. Keep a separate protected off-device copy. These files contain business data and password hashes and are unencrypted. Restore only trusted snapshots to a new path. Sessions, invitations, recovery codes and installation administrator grants are cleared. Sign in with the password as of the snapshot, reissue codes and designate the operator again. See the [recovery rehearsal](PILOT_GUIDE.md#recovery-rehearsal).

## Account access

Sign in to a reusable account and select **Account**. Set a unique test password under **Change password**. After signing back in, choose **Generate recovery code**, confirm your current password and store the code privately. It appears only once. A new code replaces the previous one. Any password change or reset invalidates the code and signs out every session for that account.

If you forget your password, select **Forgot password?** at sign-in. Enter the account email, saved code and new password. Sign in again and generate a replacement code. Password reset requires a previously saved code. Reset links are not sent by email. Sample workspaces have randomly generated credentials and are intended for one session.

Use **Sign out other sessions** to end other logins for your account while keeping the current browser signed in. An already open page can display its previous contents until it refreshes or makes another request.

## Workspace settings

Sign in as the workspace owner and open **Settings**. Change the business name or the template field label. Currency can change only when there are no deals because Daymark does not convert amounts.

- Add, rename or reorder up to eight intermediate stages. New, Won and Lost stay fixed. Renaming a stage moves its deals with it. Move deals elsewhere before removing a stage.
- Add up to ten text, number or date fields. Field types are fixed once saved. Renaming preserves values. Clear a field on all contacts before removing it. Contact search includes custom values.
- Select **Save settings** to apply changes. Other users should refresh. Custom columns use the saved labels in CSV files. The template field keeps the standard Detail header. Dates use YYYY-MM-DD and numbers accept up to six decimal places.

## Follow-up calendar

Open **Calendar** to see pending follow-ups on open deals. Select a day or use **Jump to date**. Filter by deal owner, choose a contact under **Schedule for**, then select **Schedule follow-up**. Enter the action and save. Select an existing action to change its date or mark it done. The undated link opens the filtered list of tasks without dates. Calendar entries stay inside Daymark.

## Sales reports

Use **Reports** to filter closed outcomes by date and current owner. The last 3, 6 or 12 months include the current month to date. All time includes undated deals and shows the six most recent months in the chart.

- Win rate divides won deals by all closed deals in the selection. Contact wins divides unique contacts with a win by distinct contacts with deals for the selected owner across all dates. Lead pipeline conversion uses converted enquiries divided by all enquiries of that type. A dash means the denominator is zero.
- Won deal values are estimates in the workspace currency. Owners can separately record invoice payments in Billing. Team results use current owners and values. Reassigning, reopening or deleting a deal changes the report.
- Moving an open deal to Won or Lost defaults its close date to today. Reopening clears the date. CSV accepts an optional **Close date** in YYYY-MM-DD format for closed deals. Dates after today are rejected. Select a deal under **closed without dates** to supply missing history. Contact exports include the close date.

## Limits and storage

- Industry templates provide the initial stages and a text field. One currency per workspace. Dates use the computer running the server. Amounts are estimates for sales tracking.
- A contact may have several deals. Each deal supports up to 100 follow-ups including completed work. All follow-ups share the deal owner. Members can add, edit and complete tasks. Owners can also remove saved tasks. Email is required and unique per workspace. Each sign-in email can belong to one organization.
- Upload UTF-8 CSV with headers, at most 100 columns, 500 nonblank data rows and 500 KB. Match Name and Email once each. Ignore unwanted columns. Select **Preview rows** after each mapping change. Use **Show skipped rows only** to inspect issues. Correct source values in the original file and upload again. **Cancel import** discards the preview. Save Excel sheets as CSV first. For non-marketing templates, substitute a valid stage for Discovery or Proposal if present. Blank stages become New. Use numeric amounts without symbols and YYYY-MM-DD dates. Imported records are assigned to the importer.
- CSV exports produce one row per deal with an optional Deal title. Imports add new contacts and their first deal only. Repeated email addresses are skipped. Add repeat deals from History. CSV imports create at most one follow-up per deal. Contact exports include only the earliest pending action and exclude other tasks, users, assignees, invitations and activity history. Formula-like text receives an apostrophe on export. An export is not a database backup.
- Records, local sessions and sample workspaces persist in pilot.sqlite3 on this computer. Sign out on shared devices. With the app stopped, move this database to a private location to start fresh. Do not share the database or .venv.
- The FastAPI server binds to loopback. Workspace separation is enforced in the application over SQLite. The optional PostgreSQL backend adds row security for CRM data. No public hosting, independent security review, managed off-device recovery, email verification, email-based resets, guaranteed delivery or payment processing. Do not publish this server or use live customer data.
- The front end uses ordinary JavaScript and CSS without a build step. The server is in main.py. Daymark is a working name.

## One week of work for a solo founder

Assume 6 focused hours each day (42 total). Start from the supplied build. The deadline is a guided demonstration and a decision on the next investment.

| Day | Work | Finish when |
|---|---|---|
| 1 | Run the tests and demo. Invite two agency owners to a day-seven walkthrough. | Both a blank workspace and a sample workspace open on your machine. |
| 2 | Try separate organizations and the member role in different browser profiles. | Each organization sees only its own data. Members without extra permissions cannot invite, delete, import or export. |
| 3 | Rehearse a proposal from a new lead to a closed deal. Review desktop and mobile layouts. | The due list and pipeline totals reflect each stage change. |
| 4 | Rehearse importing two fictional spreadsheets, including duplicates, a missing email and unsupported columns. | Every row is accounted for. Canceling saves nothing. Export and compare the accepted rows. |
| 5 | Ask one user to start from scratch and another to import, without coaching. | Record the time to the first scheduled follow-up and every confusing step. |
| 6 | Fix blocking defects. Repeat tests and restart with a copied test database. | Both journeys work after restart. Stop the demo if data crosses workspaces. |
| 7 | Demonstrate with sample data. Ask whether they would commit to a paid pilot once deployment safeguards are in place. | Record what they would replace, the price they would consider, and the blocker to adoption. |

## Coverage of the 26 proposed modules

| Area | Included in the local pilot | Still outstanding |
|---|---|---|
| 1–6 · Accounts and teams | Registration, login, separate workspaces, currency, team invitations, five roles, member grants, installation dashboard, password changes, recovery codes and session controls | Email verification, departments, time zones and per-record access |
| 7–9 · Setup | Templates, a blank or sample account and overview | Questionnaire and configurable dashboard |
| 10–16 · Sales | Companies, linked contacts, multiple deals per contact, customer timeline, pipeline, multiple follow-ups with owner and date filters, monthly calendar, notes, configurable stages and typed fields | Dropdown fields, bulk deal migration |
| 17–20 · Migration | CSV header mapping, preview, duplicate and invalid row checks, health flags | Excel parser, full sandbox and bulk automation |
| 21–24 · Support | Stage tasks, in-app reminders, due list, summary counts, pipeline values, sales and team reports, email drafts, optional SMTP, proposals, quotations, file uploads, invoice PDFs, manual payments and balances | Automated email notifications, custom reports and payment processing |
| 25–26 · Operations | Session handling, workspace checks, recent activity, contact CSV export | Independent security review, production data isolation, restore testing, complete export |

Before any external launch, decide on managed authentication, deployment and recovery. Move to production storage with tenant isolation tests. Review all customer data handling and independently test security before accepting real records.
