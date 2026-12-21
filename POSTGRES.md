# Phase 1 deployment guide

Daymark runs on SQLite by default. PostgreSQL is opt-in. Use fictional data until the deployment, access controls, recovery and data handling have been reviewed. This release has no managed identity provider, email verification or MFA.

## Phase 4 upgrade

For an existing database with modules and lead pipelines, stop the server, back up the database and apply the shared inbox tables once as schema owner. New installs include this step.

```sh
psql 'service=daymark_install' -v ON_ERROR_STOP=1 -1 -f inbox.sql
```

See [channel setup](INBOX.md) before connecting any dedicated business accounts.

## Rehearse with disposable data

Install the PostgreSQL server utilities and use a non-root account. The test script creates a temporary cluster with a private Unix socket, disables TCP, imports an SQLite fixture, checks credentials and attachments, runs the API suite, checks the HTTPS configuration on loopback and removes the cluster.

```sh
.venv/bin/python -m pip install -r requirements-postgres.txt
tests/postgres.sh
```

## Set up a dedicated database

Use a separate database owner for installation. Provision a login named daymark_app with no administrative privileges, inherited roles, schema ownership or BYPASSRLS. The runtime checks that the role is restricted and row security is active on deals. For example, a database administrator can run the following in psql. Set a password through the interactive prompt if using password authentication.

```sql
CREATE ROLE daymark_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
\password daymark_app
```

Configure two libpq services in protected host configuration. In the examples, daymark_install connects as the database owner and daymark_web connects as daymark_app to the same dedicated database. Keep the owner credentials outside the web service account. Use a private socket or certificate-verified TLS for the database connection. Do not put secrets in source control or command history.

For an empty deployment run once from the project root.

```sh
DAYMARK_PG_ADMIN='service=daymark_install' .venv/bin/python postgres.py
```

### Import an existing SQLite installation

Use this command **instead of** the empty deployment command. Stop writes, keep a protected original and rehearse on a copy. The source should already have the current Daymark SQLite schema. The installer reads the source in a snapshot and creates a fresh daymark schema in one transaction. It refuses to replace an existing schema. Check every printed table count against the source.

```sh
DAYMARK_PG_ADMIN='service=daymark_install' .venv/bin/python postgres.py --from-sqlite /private/copy.sqlite3
```

Account password hashes, member roles, records, attachments and settings are retained. Active sessions, invitations, recovery codes, throttle counters and installation grants are excluded. Users must sign in again, generate new recovery codes and reissue invitations. Interrupted sends become Unknown. Verify sign-in, deals and document downloads before enabling writes. To roll back before accepting writes, stop the new service and restart with the old SQLite file and no PostgreSQL variables. After accepting writes, reconcile changes before switching back.

## Phase 2 upgrade

New installations include modules automatically. For a database already initialized by Phase 1, back it up, stop writes and run this once as the schema owner before starting the new application. Verify the two module tables and their row policies before serving requests.

```sh
psql 'service=daymark_install' -v ON_ERROR_STOP=1 --single-transaction -f modules.sql
```

## Lead management upgrade

The installer includes the lead tables for new databases. For an existing PostgreSQL deployment, complete the Phase 2 upgrade first. With the application stopped and a verified backup, run the following once as the schema owner.

```sh
psql 'service=daymark_install' -v ON_ERROR_STOP=1 --single-transaction -f leads.sql
```

The application seeds the industry lead types on first access. Existing deals remain unchanged.

## Run and administer

```sh
DAYMARK_POSTGRES='service=daymark_web' .venv/bin/python main.py
```

The default listener is 127.0.0.1 on port 8000. Sign up or use an imported owner account. In a separate administrative shell substitute that owner's email.

```sh
DAYMARK_PG_ADMIN='service=daymark_install' .venv/bin/python operations.py designate owner@example.test
DAYMARK_PG_ADMIN='service=daymark_install' .venv/bin/python operations.py revoke owner@example.test
```

Refresh to update the Admin navigation. A designated owner can see workspace metadata, counts and access events. Suspending a workspace revokes sessions and pending invitations. Members can sign back in after reactivation. Existing data stays intact. Workspaces containing installation administrators are protected from suspension.

For HTTPS staging, set DAYMARK_HTTPS_HOST to the exact lower-case DNS name without a port. The trusted reverse proxy must terminate TLS, preserve Host and overwrite forwarded protocol and client IP headers. Restrict access to the application port to this proxy. The server enforces HTTPS and matching browser origins, sets Secure cookies and disables demo registration. Self-service workspace registration remains enabled. Limit request sizes, registration and traffic at the proxy. No proxy, certificates or public endpoint are provisioned by these scripts.

## Operational limits

- Set up PostgreSQL backups, retention and restore rehearsals separately. SQLite scheduled snapshots and the web backup button are disabled in PostgreSQL mode. A full PostgreSQL restore can restore old sessions and grants. Invalidate those before reconnecting users.
- Workspace operations acquire an organization row lock. The API still loads whole-workspace state and opens database connections per request. Measure load before scaling. Restrict mail submission to a single configured sender. Review interrupted sends manually.
- CRM row policies use transaction-local identifiers set by the trusted application. They protect against missing query filters. Authentication, membership, organization metadata and administrator access use application authorization. Anyone with unrestricted SQL access to the runtime role could set these identifiers. Keep the application credentials private.
