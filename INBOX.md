# Phase 4 · Shared inbox

## Try it locally

Use fictional records. Open **Inbox → New conversation**, choose a contact or enter a sender address, and select a channel. You can also start from **Contacts → History → Open shared conversation**. One workspace thread represents one channel and address.

- All workspace members can read the shared inbox, including viewers. Private drafts and mail submitted from **Customer email** remain separate. Owners, managers and members can record calls, log messages, assign work, create leads and leave internal notes. Owners alone can manage templates, import email or submit external messages.
- **Manage** links a contact, assigns responsibility and tracks Open, Waiting and Closed status. The first incoming email from a known address links automatically. Other senders can be linked manually. **New lead** opens the workspace lead form and attaches the contact to the conversation when saved. Choose the correct type and supply any missing name, email or required answers.
- Choose **Internal note** and select a teammate to mention them. Mentions and due follow-ups appear in **Reminders**. Unassigned due steps go to the owner. Clear mentions in Inbox. **Refresh** loads the latest conversations and last 100 entries for the selected thread. The page does not stream messages.
- **Templates** supports `{{name}}`. **Follow-ups** schedules up to three suggested replies on increasing dates. **Review step** loads the next reply. An accepted send or a saved outgoing or call log from that step advances the sequence. Incoming messages and closing the conversation cancel outstanding steps. Review and confirm each send. Calls are logged manually.
- **Incoming**, **Outgoing** and **Call** log activity only. **Send** appears for owners with a configured transport. Accepted means the provider accepted the request. Check the provider for actual delivery, uncertain outcomes or interrupted submissions before sending again. The app never retries automatically.

## Configure providers

SQLite creates the tables on launch. A new PostgreSQL installation includes them. Existing PostgreSQL installations with lead support must apply `inbox.sql` once as schema owner before starting the new server.

Open **Inbox → Channels** as owner to find the workspace number and callback URLs. Put a JSON object in a protected server environment variable named `DAYMARK_CHANNELS_<workspace number>`, for example `DAYMARK_CHANNELS_42`. Supply only the groups in use, using strings for all values. Restart the server after changes. The example below uses placeholders.

```json
{
  "version": "vNN.0",
  "app_secret": "<Meta app secret>",
  "verify": "<unique callback verification token>",
  "whatsapp_id": "<phone number ID>",
  "whatsapp_token": "<access token>",
  "facebook_id": "<Page ID>",
  "facebook_token": "<Page access token>",
  "instagram_id": "<Instagram business account ID>",
  "instagram_token": "<Facebook Login access token for Instagram messaging>",
  "sid": "<Twilio account SID>",
  "auth": "<Twilio auth token>",
  "sms_from": "<sender number with country code>",
  "provider": "Gmail",
  "mailbox": "<dedicated team mailbox>",
  "oauth": "<IMAP OAuth access token>"
}
```

Keep secrets outside the repo and use separate provider identities for each tenant. Check the workspace number before configuring credentials or restoring a database. The Channels page checks configuration presence, not account connectivity. Use [HTTPS staging](POSTGRES.md) for external callbacks. Preserve the public host, path and scheme, redact query strings at the reverse proxy, and limit webhook traffic. Localhost is for development.

### Meta

Set the Graph version supported by your app. Configure the GET verification and POST delivery endpoint at `https://<host>/hooks/<workspace>/meta`. Subscribe the provider app to messages from the corresponding business accounts. The receiver verifies the raw request signature, filters account IDs, ignores echoes and deduplicates message IDs. The adapter supports WhatsApp Cloud API, Messenger Page conversations and Instagram professional accounts via Facebook Login. It uses graph.facebook.com. Use [Meta's Messenger Platform examples](https://www.postman.com/meta/messenger-platform-api/request/0mu35la/text-message) and [WhatsApp Cloud API documentation](https://developers.facebook.com/docs/whatsapp/cloud-api/reference/messages/) when configuring provider permissions.

These are text replies to existing inbound conversations. The app does not handle attachments, message status callbacks, ad lead forms, approved outbound marketing templates or provider onboarding. Verify provider permissions, consent and reply windows before sending. CRM reply templates are local snippets only.

### SMS

Set the incoming messaging webhook on the Twilio number to POST to `https://<host>/hooks/<workspace>/sms`. The service verifies the [Twilio webhook signature](https://www.twilio.com/docs/usage/webhooks/webhooks-security), account and destination. Enter numbers with + and country code. Outbound submissions use the [Messages API](https://www.twilio.com/docs/messaging/api/message-resource). Configure opt-outs with the provider and check consent before replying.

### Email

Use a dedicated shared mailbox. Set provider to `Gmail` or `Outlook`. Supply a token with IMAP access for the account using [Gmail XOAUTH2](https://developers.google.com/workspace/gmail/imap/xoauth2-protocol) or [Microsoft OAuth for IMAP](https://learn.microsoft.com/en-us/exchange/client-developer/legacy-protocols/how-to-authenticate-an-imap-pop-smtp-application-by-using-oauth). Token issuance and renewal are external. OAuth sign-in and automatic refresh are not included.

**Channels → Import recent mailbox messages** reads the latest 25 inbox messages without marking them read, at most 64 KiB per message and up to 8,000 text characters. Identical raw content in that window is deduplicated. HTML-only messages and attachments may require opening the original. This is a manual recent-message import, not a complete mailbox mirror. All imported content becomes visible to the workspace. The existing [SMTP settings](README.md) control outbound email separately for one configured installation owner. Match the sender and team mailbox for a consistent reply address.

## Verification

Run `.venv/bin/python -m unittest -v`, `.venv/bin/python tests/incoming.py` and `bash tests/postgres.sh`. The browser suite in `tests/proposal.cjs` includes desktop and mobile inbox checks. The fixtures exercise a local SMTP server, simulated IMAP and HTTP provider calls, and signed local webhook requests. Real provider credentials and live deliverability require separate testing.
