# Daymark pilot rehearsal

Use fictional contacts and disposable passwords on one computer. Launch with `python3 start.py`. Allow time for a first-run dependency download. Use separate browser profiles for each person. Do not expose the server to the network.

## Two uncoached trials

Give each participant one prompt. Start timing when they see the sign-in screen. Stop when they can show the saved action and date in Follow-ups. If they get stuck, note the screen and what they tried before giving assistance.

- **Blank start** — Create an agency workspace. Add a proposal for Casey at casey@example.test worth 1,500. Schedule a call tomorrow and show who owns it.
- **Import start** — Create a marketing workspace. Bring in the valid contacts from tests/agency.csv, find Morgan's scheduled action and change its date to tomorrow.

| Trial | Time to first dated follow-up | Confusing step or error | Help needed | Outcome |
|---|---|---|---|---|
| Blank start | Pending | | | |
| Import start | Pending | | | |

## Facilitator checks

1. Start in a new marketing workspace. Preview leads.csv. Cancel and verify zero contacts. Repeat and commit two rows.
2. Upload tests/agency.csv. Map Client to Name and Mailbox to Email. Ignore Campaign ID. Preview two accepted rows and three skipped rows. Check the duplicate, impossible date and missing address. Commit and verify four contacts in total.
3. Export from Contacts. Check that Morgan West has a proposal worth 1,250.50, a Call back action and a due date of 2027-03-04. Confirm the invalid addresses were excluded. Keep the CSV private.
4. Invite a second profile from Team. Assign Morgan to that member. Verify My deals in the member profile and that import, export and deletion are unavailable.
5. Add a second dated action. Complete the first, close the proposal as Won and reopen it. Verify only the remaining action returns to the queue and the deal value is counted once.

6. From Contacts, select Morgan's History. Add a second named deal with a separate follow-up. Record a call. Open Westside through Companies and confirm Morgan's timeline shows both deals and the call.

7. As the workspace owner, prepare a fictional quotation for 1,000. Mark it shared and accepted for the rehearsal, create its invoice, then record a fictional 250 payment. Verify that Billing and the downloaded PDF show 750 outstanding. No real payment is made.

Stop the demo if any workspace displays another workspace's data. Record the failed step and reproduce it with synthetic data before continuing.

## Recovery rehearsal

With the project environment activated, run `python operations.py backup`. Restore its printed path with `python operations.py restore SNAPSHOT /private/path/to/copy.sqlite3`. Choose a new path. Stop the original server before starting the recovered instance on the same port.

```sh
DAYMARK_DB="/private/path/to/copy.sqlite3" python main.py
```

Sign in again and compare the workspace, record count, owners, completed steps and remaining dates. Verify a change saves on the copy. Stop the test server and run the normal launcher to return to the original. The copy retains password hashes but clears sessions, invitations, recovery codes and installation grants. Never distribute it with the application.

## Guided walkthrough and decision

Demonstrate only after the two trial results are available. Ask which tool this could replace, what would prevent a trial, and what price would be reasonable once deployment safeguards are in place. Record each answer separately from internal assumptions.

| Participant | Tool replaced | Adoption blocker | Price considered | Pilot commitment |
|---|---|---|---|---|
| 1 | Pending | | | |
| 2 | Pending | | | |
