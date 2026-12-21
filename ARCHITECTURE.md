# Daymark architecture

The local Python launcher creates a virtual environment and starts FastAPI on 127.0.0.1. Uvicorn serves the static web directory and JSON actions under /api. The browser uses ordinary JavaScript, HTML and CSS. There is no frontend build step.

## PostgreSQL and access boundaries

The [deployment guide](POSTGRES.md) describes the separate schema owner and runtime roles. The API locks the organization row, rechecks the session and sets transaction-local member and organization identifiers. CRM row policies scope data to the organization and personal reminder mutes to the member. Composite foreign keys prevent cross-organization links. A database view supplies per-workspace deal counts to the installation dashboard. Authentication and administration tables remain application-scoped. The web role has read-only access to operator designations.

Authentication attempts are counted in separate committed transactions. Each minute the application allows up to 100 sign-in and registration attempts per client IP, a separate 100 password confirmation attempts per IP, eight per email and authentication action, and twelve password confirmations per session. The hosted configuration requires HTTPS, a matching request origin and Secure cookies.

## Data and access

SQLite defaults to pilot.sqlite3. DAYMARK_DB overrides its location for isolated tests. The org, member, session and invitation tables provide workspace membership and access. The server derives the organization from the session, scopes deals and activity to it, and checks the current member header on mutations. Contact email is unique within an organization. workflows.py enforces role and grant checks. The API loads the current role each request. Invitation roles and issuer IDs, member grants, automation settings and personal snoozes are added during startup. Access changes clear the affected sessions and invites transactionally. Owners retain deletion rights.

A transaction covers each save and its activity entry. Deal versions reject stale writes with HTTP 409. The client reloads state after a successful write. Other sessions must refresh to see changes.

## Companies, contacts and history

customers.py migrates the older deal table in a single immediate SQLite transaction. It transfers identity and custom fields to contacts, creates companies by workspace and case-folded name, preserves deal IDs and the sequence counter, verifies row counts and removes the legacy table. Existing logs cannot reliably identify historical contacts, so the timeline starts at migration.

Contact email is unique within a workspace. Companies may have no contacts. A contact can have multiple deals or enquiries. A scoped join returns flattened deal rows for the UI. Editing shared identity or contact fields bumps sibling deal versions. Renaming a company bumps every linked deal version. Each deal retains its own tasks, stage, template detail, owner, notes and value.

The history endpoint checks workspace membership before returning a contact's timeline. Updates and manual interactions append customer_event records with UTC time and actor. Removing the last deal also removes its contact and cascades to history. Removing a linked company is blocked. Only owners can delete. CSV export emits each deal, while import continues to reject duplicate contact emails.

## Follow-ups

Each deal stores JSON including its owner, stage, version and tasks. Tasks have next, due and done fields. They inherit the deal owner and share its version. Members may edit task content and status but cannot reduce the saved task count. Tasks have no independent identifiers or immutable history.

Existing JSON with a next action or due date becomes one pending task on read. Empty legacy records produce an empty list. No bulk migration is needed. On save, pending tasks come first in date order with undated work last, followed by completed tasks. The first pending task supplies the legacy next and due fields for contact cards and CSV. Old clients can still update that first action.

The browser counts pending tasks on open deals for follow-up totals. Pipeline values use deals. Contact counts and lead conversion use distinct contact IDs. Won and Lost preserve tasks while hiding them from the queue. Local server dates determine overdue status. CSV carries only one task per record. Preserve the SQLite database for full recovery.

## Import transactions

Owners send a UTF-8 CSV to the columns endpoint. The server suggests field names by header position. Empty mappings mean ignore. Preview validates mapped rows against workspace stages, dates and emails. Skipped rows include mapped source values so the owner can diagnose them. No pending batch is stored.

The browser invalidates a preview when the selected file or mapping changes. On confirmation the server repeats validation inside its write transaction. A digest binds the preview to the workspace, importer, file, mapping and resulting rows. Changed results produce HTTP 409 before any insert. The digest detects changes. Session and role checks authorize access.

## Calendar

The calendar groups pending tasks on open deals by their existing ISO due dates. Month calculations use UTC to avoid daylight saving shifts. Today comes from the server. Selecting a scheduled action opens its task index in the versioned deal editor. Scheduling pre-fills a new task and persists it only when the contact is saved. No additional storage is required.

## Reports

The server maintains closedOn in deal JSON. Legacy records default to an empty string. A new closed deal or an open-to-closed transition defaults to the server date. CSV imports preserve missing dates. Reopening clears the field. A change between Won and Lost retains the existing date unless edited.

The browser computes reports from workspace state. Date filters select closed outcomes by calendar month. Open pipeline and all-time lead conversion ignore the date filter. All metrics respect the owner filter. Monthly sums use integer cents. Current values and ownership can change prior results because the model stores a single current outcome per deal.

## Lead management

leads.py defines industry presets and maintains each organization's revisioned lead_config. Each type has a stable identifier, a named pipeline, field definitions, source choices, a routing rule, a qualification threshold and a conversion destination. Lead records reference a workspace contact and keep their own answers, assignment, next action, stage, score and event history. The server checks active team membership and recalculates scores. The client score is a preview.

A workspace lock serializes assignment and conversion. Updates require the current configuration revision and lead version. Conversion verifies qualification, creates the target through the existing deal or module path and closes the enquiry in the same transaction. Objects retain their original identifiers. A removed destination leaves the conversion in the history. Contacts can now have zero deals when linked to an enquiry. Email is still the tenant-specific identity key.

## Industry modules

industry.py defines the starter registers. modules.py validates and persists role access, workflow steps, typed fields and ordering as a revisioned module_config per organization. New sign-ups save their choices during setup. Previously configured organizations start with the matching catalog defaults, which are persisted at first use. A settings change adds new industry suggestions without replacing previous definitions.

module_item stores versioned records under an organization and a stable module key. The API derives the tenant from the session, validates referenced contacts, checks module rights and filters returned definitions and records by role. Removing a CRM contact leaves a module record with a missing link. Activity messages omit record names and contents. PostgreSQL uses row policies on both tables. Dashboard metrics, calendar entries and date notices derive from the visible records in the browser.

## Workspace configuration

The authenticated member determines the organization for each request. The nullable org.industry column tracks whether the owner has finished setup. New browser workspaces start with an empty template and receive only onboarding state until the owner selects an industry. A preexisting template identifies an upgraded workspace whose pipeline must be preserved. Invited members inherit workspace settings. Demo and legacy clients that provide a template at creation start configured.

The workspace_settings table stores one JSON document per configured organization. Older workspaces use the original template at revision zero until an owner saves settings. The browser includes the configuration revision with edits and CSV requests. Configuration changes invalidate stale previews.

The settings transaction validates labels, field types and usage, rewrites affected stage names, increments affected deal versions and records an activity event. Fixed stage names define open and closed behavior. Extra fields use generated keys in contact JSON, so changing the display label preserves values. CSV mapping and export derive additional columns from the current workspace only.

## Account access

The recovery table holds one SHA-256 digest per member. Issuing a 24-byte random code replaces the stored digest. Only the issuance response returns the code. State includes the signed-in account's email, session count and a boolean recovery indicator. Account operations derive the member from the authenticated session and check the existing password before changing a password or issuing or revoking a code.

Recovery matches an email and the digest of a previously saved code. Successful password replacement writes a freshly salted scrypt password hash and deletes that member's sessions and recovery digest in the same transaction. The client returns to sign-in. Restoring an older database may restore old credentials, session records and recovery digests. Use synthetic data only.

## Customer mail

outbox.py scopes outgoing messages by organization, member and contact. SMTP is disabled without matching environment configuration. The server derives the recipient from the contact, checks the reviewed address, sender and message version, and claims the draft before releasing the database transaction for network I/O. The same draft version cannot submit twice.

A subsequent transaction records the outcome and adds a timeline entry for acceptance. The single-process server converts interrupted Sending rows to Unknown at startup. No worker retries messages automatically. Message bodies remain in the configured database and are excluded from the shared timeline and contact CSV. TLS connections use the default certificate trust store. The local capture option permits only 127.0.0.1 and never attempts authentication.

## Deal documents

sales_docs.py stores each document under its workspace and deal with a version, status, timestamp, JSON data and optional binary attachment. Workspace state excludes attachment bytes. The download endpoint rechecks workspace and version before returning an attachment or rendering a generated document through ReportLab. Attachments are served as downloads.

The server computes totals in integer hundredths. Draft saves capture business and customer details. Shared records cannot be edited or deleted. Status updates append customer and workspace history and never change the deal value or stage. Expiration uses the server date and does not overwrite the stored status. A deal with documents is protected from deletion.

## Invoices

billing.py stores one immutable issued invoice snapshot plus a versioned list of manual payment entries and reversals per invoice. Amounts use integer hundredths. Source documents must be accepted. The write transaction checks for existing active conversions, and a unique workspace request ID protects repeated submissions of the same form. Finance actions require Owner access. State omits invoice data for members. Shared activity includes an action and invoice number only.

Balances and statuses are derived from non-reversed entries, void status and the server date. Billing history is retained when a payment is corrected. Financial summaries are operational views of current records, so a correction changes prior monthly totals. No payment service is called.

## Follow-ups and installation operations

Rules run inside the deal save transaction. They use the same validation, ordering and summary logic as manual tasks. Stage renames update rule references. Reminders derive from open deals and server dates. Snoozes are scoped to the user, deal, task text, date and occurrence.

operations.py uses the SQLite online backup API, checks required tables, integrity and foreign keys, removes transient credentials and installation privileges and checks again before linking a private temporary file to a new destination. The lifespan worker runs the copy outside the event loop. The installation dashboard requires a locally designated owner. Workspace names, industries, status, counts, administrator activity and backup metadata appear in the dashboard. Recovery is a host CLI operation.
