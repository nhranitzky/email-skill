---
name: email
description: Read, search, send, reply to, and manage email via the bundled IMAP/SMTP CLI. Use when the user wants to check mail, read messages, search mail, send a message, reply, list folders, move or delete messages, flag messages, or mark messages read or unread.
version: 1.0.0
author: N.Hranitzky
license: MIT
platforms: [macos, linux]
metadata:
  hermes:
    tags: [email, imap, smtp, cli, productivity]
    config:
      - key: EMAIL_CONFIG_FILE
        description: "Optional path to the email CLI config.yaml. Defaults to ~/.config/email/config.yaml when unset."
        default: "~/.config/email/config.yaml"
        prompt: "Path to email config.yaml"
---

# Email Skill

Use this skill to read, search, send, reply to, and manage email through the bundled IMAP/SMTP CLI.

Always invoke the CLI through the skill-relative launcher:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email
```

The launcher manages Python dependencies through the environment's installed `uv`.



## Safety Rules

- Prefer `--output json` for commands that produce data, then summarize relevant results for the user.
- Send and reply when recipient, subject, body, attachments, and reply target are clear. Ask a clarification question if any of those are materially ambiguous.
- Normal `manage delete` moves the message to the configured trash folder and may run when the user's intent is clear.
- Require explicit confirmation before `manage delete --permanent`, unless the user already asked for permanent deletion in the same turn.
- Before replying to a message by UID, read or otherwise verify the target message when the user has not clearly identified it.
- Do not modify allowlists automatically. If an allowlist blocks an operation, report the error and stop.
- For message bodies longer than a short one-liner, create a temporary body file and pass `--body-file` instead of stuffing long text into a shell argument.

## Common Workflow

1. Identify the intent: list, read, send, reply, search, folders, or manage.
2. Gather missing required parameters such as UID, folder, recipient, subject, body, destination folder, or attachment paths.
3. Use JSON output for inspection and automation.
4. Summarize results clearly without exposing secrets.

## List Messages

List the inbox:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email list --output json
```

List unread messages:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email list --unread --output json
```

List a specific folder with pagination:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email list --folder "Sent" --limit 10 --offset 0 --output json
```

JSON output is an array of message summaries containing `uid`, `seen`, `subject`, `from`, `date`, `size`, and `flags`.

## Read A Message

Read one message by IMAP UID:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email read 42 --output json
```

Read from a specific folder:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email read 42 --folder "Sent" --output json
```

Save attachments:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email read 42 --save-attachments /path/to/dir --output json
```

Avoid marking a message read:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email read 42 --no-mark-read --output json
```

JSON output includes `uid`, `subject`, `from`, `to`, `cc`, `date`, `date_dt`, `message_id`, `in_reply_to`, `references`, `body_plain`, `body_html`, `body`, `attachments`, and `flags`.

## Send A Message

Send a short plain-text message:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email send --to alice@example.com --subject "Hello" --body "Hi Alice" --output json
```

Use aliases when configured:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email send --to team --subject "Update" --body-file /path/to/body.txt --output json
```

Add CC recipients or attachments:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email send --to alice@example.com --cc manager@example.com --subject "Report" --body-file /path/to/body.txt --attach /path/to/report.pdf --output json
```

Send HTML:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email send --to alice@example.com --subject "HTML" --html-file /path/to/message.html --output json
```

If neither `--body`, `--body-file`, nor `--html-file` is supplied, the CLI prompts on stdin. Prefer passing body content explicitly.

## Reply To A Message

Reply by UID:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email reply 42 --body "Thanks" --output json
```

Reply to all and use a body file:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email reply 42 --reply-all --body-file /path/to/reply.txt --output json
```

Reply from a specific folder and add CC:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email reply 42 --folder "Work" --cc manager@example.com --body-file /path/to/reply.txt --output json
```

## Search Messages

Search message body text:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email search invoice --output json
```

Search by sender, subject, dates, unread state, flag state, size, folder, or limit:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email search --from boss@example.com --unread --output json
${HERMES_SKILL_DIR}/scripts/bin/email search --subject "Meeting" --since 2026-01-01 --before 2026-02-01 --output json
${HERMES_SKILL_DIR}/scripts/bin/email search report --folder "Archive" --flagged --limit 20 --output json
```

JSON output has the same message-summary shape as `list`.

## List Folders

List folders:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email folders --output json
```

Include total and unread counts:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email folders --counts --output json
```

## Manage Messages

Move a message:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email manage move 42 --to "Archive" --output json
```

Move from a specific source folder:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email manage move 42 --from "Spam" --to "INBOX" --output json
```

Delete to trash:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email manage delete 42 --output json
```

Permanently delete only after explicit confirmation:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email manage delete 42 --permanent --output json
```

Flag or unflag:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email manage flag 42 --output json
${HERMES_SKILL_DIR}/scripts/bin/email manage unflag 42 --output json
```

Mark read or unread:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email manage mark-read 42 --output json
${HERMES_SKILL_DIR}/scripts/bin/email manage mark-unread 42 --output json
```

## Details

 
For full CLI details, use `${HERMES_SKILL_DIR}/scripts/README.md`.

## Troubleshooting

| Error or symptom | What to do |
|---|---|
| `Config file not found` | Tell the user to create the config at `~/.config/email/config.yaml` or set `EMAIL_CONFIG_FILE`. |
| `config.yaml is missing ...` | Tell the user which required section is missing: `account`, `imap`, `smtp`, or `password.env_var`. |
| `Environment variable '...' is missing or empty` | Tell the user to set the password env var named in their config. Do not ask for the password value. |
| `Unknown alias` | Ask for a full email address or tell the user to define the alias in config. |
| `Send blocked ... allowlist` | Report that the recipient is blocked by `allowlist.send`; do not retry or edit the allowlist. |
| `Read blocked ... allowlist` | Report that the sender is blocked by `allowlist.read`; do not retry or edit the allowlist. |
| `IMAP connection failed` | Ask the user to verify IMAP host, port, TLS settings, username, and credentials. |
| `SMTP connection failed` | Ask the user to verify SMTP host, port, TLS settings, username, and credentials. |
| `Could not save to Sent` | Run `folders --output json` and ask the user to adjust `defaults.sent_folder` to a valid folder. |
| Folder name contains spaces | Quote the folder name in shell commands. |
| No messages returned | Widen filters, check the folder, increase `--limit`, or remove `--unread`. |
