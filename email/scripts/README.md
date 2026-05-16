# Email CLI Reference

This document describes how to use `email` after it is available on your `PATH`.
It intentionally does not cover installation.

## Command Overview

```bash
email [GLOBAL_OPTIONS] COMMAND [COMMAND_OPTIONS] [ARGUMENTS]
```

Available commands:

| Command | Purpose |
|---|---|
| `list` | List messages in a mailbox folder |
| `read` | Read one message by IMAP UID |
| `send` | Compose and send a message |
| `reply` | Reply to an existing message |
| `search` | Search messages server-side with IMAP criteria |
| `folders` | List available IMAP folders |
| `manage move` | Move a message to another folder |
| `manage delete` | Delete or permanently expunge a message |
| `manage flag` | Add the flagged/starred marker to a message |
| `manage unflag` | Remove the flagged/starred marker from a message |
| `manage mark-read` | Mark a message as read |
| `manage mark-unread` | Mark a message as unread |

## Global Options

These options are available on the top-level command:

| Option | Description |
|---|---|
| `--version` | Show version and exit |
| `--help` | Show top-level help and exit |
| `--install-completion` | Install shell completion for the current shell |
| `--show-completion` | Print shell completion setup for the current shell |

Examples:

```bash
email --help
email --version
email --show-completion
```

## Configuration

The CLI reads account and server configuration from YAML.

Default path:

```text
~/.config/email/config.yaml
```

Set `EMAIL_CONFIG_FILE` to use a different config file.

Required top-level sections:

| Section | Required | Description |
|---|---:|---|
| `account` | Yes | Sender identity. Requires `email`; `name` is optional |
| `password` | Yes | Password source. Requires `env_var` |
| `imap` | Yes | IMAP server settings |
| `smtp` | Yes | SMTP server settings |
| `defaults` | No | Folder and page-size defaults |
| `aliases` | No | Short names usable in `--to` and `--cc` |
| `allowlist` | No | Optional send/read allowlists |
| `logging` | No | Optional Loguru file logging |

Minimal example:

```yaml
account:
  name: "Your Name"
  email: "you@example.com"

password:
  env_var: "EMAIL_PASSWORD"

imap:
  host: "imap.example.com"
  port: 993
  ssl: true
  starttls: false

smtp:
  host: "smtp.example.com"
  port: 587
  ssl: false
  starttls: true
```

Password example:

```bash
export EMAIL_PASSWORD="your-app-password"
```

If `imap.username` or `smtp.username` is omitted, the CLI uses `account.email`.

## Defaults

Optional defaults:

| Key | Default | Description |
|---|---|---|
| `defaults.inbox` | `INBOX` | Folder used when a command has no explicit folder |
| `defaults.page_size` | `20` | Default message count for `list` |
| `defaults.sent_folder` | `Sent` | Preferred folder for saved sent messages |
| `defaults.trash_folder` | `Trash` | Destination for non-permanent delete |

## Aliases

Aliases let `send` resolve short names in `--to` and `--cc`.

```yaml
aliases:
  alice: "alice@example.com"
  team:
    - "alice@example.com"
    - "bob@example.com"
```

Example:

```bash
email send --to alice --subject "Hello" --body "Hi"
email send --to team --subject "Update" --body "Status"
```

## Allowlists

Optional allowlists block operations unless the address is listed.

```yaml
allowlist:
  send:
    - "alice@example.com"
  read:
    - "alice@example.com"
```

`allowlist.send` applies to recipients in `send`.
`allowlist.read` applies to the sender of messages opened with `read`.

## Logging

Logging is disabled by default.

| Key | Default | Description |
|---|---|---|
| `logging.level` | `none` | `none`, `trace`, `debug`, `info`, `success`, `warning`, `error`, or `critical` |
| `logging.file` | `~/local/state/email.log` | Log file path when logging is enabled |

Example:

```yaml
logging:
  level: "info"
  file: "~/local/state/email.log"
```

## Output Formats

Most commands support:

| Option | Values | Default | Description |
|---|---|---:|---|
| `--output`, `-O` | `text`, `json` | `text` | Select output format |

Text output is intended for humans and uses Rich formatting.
JSON output is intended for scripts and automation.

Errors in JSON mode are written to stderr as JSON:

```json
{
  "error": "message",
  "code": "error"
}
```

## `list`

List messages in a mailbox folder.

```bash
email list [OPTIONS]
```

Options:

| Option | Values | Default | Description |
|---|---|---:|---|
| `--folder`, `-f` | text | `defaults.inbox` or `INBOX` | Mailbox folder |
| `--limit`, `-n` | integer | `defaults.page_size` or `20` | Maximum messages to show |
| `--offset`, `-o` | integer | `0` | Skip N newest messages |
| `--unread`, `-u` | flag | off | Show only unread messages |
| `--output`, `-O` | `text`, `json` | `text` | Select output format |
| `--help` | n/a | n/a | Show command help |

Examples:

```bash
email list
email list --folder Sent --limit 10
email list --unread
email list --offset 20 --limit 20
email list --output json
```

JSON output is an array of message summaries:

```json
[
  {
    "uid": 42,
    "seen": false,
    "subject": "Hello",
    "from": "Alice <alice@example.com>",
    "date": "2026-05-15 10:00",
    "size": 2048,
    "flags": ["\\Recent"]
  }
]
```

## `read`

Read one message by IMAP UID.

```bash
email read [OPTIONS] UID
```

Arguments:

| Argument | Required | Description |
|---|---:|---|
| `UID` | Yes | IMAP UID of the message |

Options:

| Option | Values | Default | Description |
|---|---|---:|---|
| `--folder`, `-f` | text | `defaults.inbox` or `INBOX` | Mailbox folder containing the message |
| `--save-attachments`, `-a` | directory | none | Save attachments to this directory |
| `--no-mark-read` | flag | off | Do not mark the message as read |
| `--output`, `-O` | `text`, `json` | `text` | Select output format |
| `--help` | n/a | n/a | Show command help |

Examples:

```bash
email read 42
email read 42 --folder Sent
email read 42 --save-attachments ~/Downloads
email read 42 --no-mark-read --output json
```

JSON output shape:

```json
{
  "uid": 42,
  "subject": "Hello",
  "from": "Alice <alice@example.com>",
  "to": "you@example.com",
  "cc": "",
  "date": "Fri, 15 May 2026 10:00:00 +0000",
  "date_dt": "2026-05-15T10:00:00Z",
  "message_id": "<message-id@example.com>",
  "in_reply_to": "",
  "references": "",
  "body_plain": "Hello",
  "body_html": "",
  "body": "Hello",
  "attachments": ["report.pdf"],
  "flags": ["\\Seen"]
}
```

## `send`

Compose and send a new message.

```bash
email send [OPTIONS]
```

Options:

| Option | Values | Default | Description |
|---|---|---:|---|
| `--to`, `-t` | text | required | Recipient address or alias. Repeat for multiple recipients |
| `--cc`, `-c` | text | none | CC address or alias. Repeat for multiple recipients |
| `--subject`, `-s` | text | required | Message subject |
| `--body`, `-b` | text | none | Message body text |
| `--body-file`, `-B` | file | none | Read plain-text body from file |
| `--attach`, `-a` | file | none | Attach file. Repeat for multiple attachments |
| `--html-file` | file | none | Read HTML body from file |
| `--from-name` | text | `account.name` | Override From display name |
| `--output`, `-O` | `text`, `json` | `text` | Select output format |
| `--help` | n/a | n/a | Show command help |

Examples:

```bash
email send --to alice@example.com --subject "Hello" --body "Hi Alice"
email send --to alice --subject "Hello" --body "Hi Alice"
email send --to team --subject "Report" --body-file report.txt
email send --to alice@example.com --subject "Report" --attach report.pdf
email send --to alice@example.com --subject "HTML" --html-file message.html
```

If neither `--body`, `--body-file`, nor `--html-file` is given, the CLI prompts
for a body on stdin. End input with a single `.` line.

JSON output shape:

```json
{
  "status": "ok",
  "action": "send",
  "uid": null,
  "folder": "Sent",
  "destination": null,
  "recipients": ["alice@example.com"],
  "message": "Message sent"
}
```

## `reply`

Reply to an existing message by UID.

```bash
email reply [OPTIONS] UID
```

Arguments:

| Argument | Required | Description |
|---|---:|---|
| `UID` | Yes | IMAP UID of the message to reply to |

Options:

| Option | Values | Default | Description |
|---|---|---:|---|
| `--folder`, `-f` | text | `defaults.inbox` or `INBOX` | Folder containing the original message |
| `--body`, `-b` | text | none | Reply body text |
| `--body-file`, `-B` | file | none | Read reply body from file |
| `--reply-all` | flag | off | Reply to original To/Cc recipients as CC |
| `--cc`, `-c` | text | none | Additional CC address. Repeat for multiple recipients |
| `--output`, `-O` | `text`, `json` | `text` | Select output format |
| `--help` | n/a | n/a | Show command help |

Examples:

```bash
email reply 42 --body "Thanks"
email reply 42 --reply-all --body-file response.txt
email reply 42 --cc manager@example.com --body "Looping you in"
```

If neither `--body` nor `--body-file` is given, the CLI prompts for a reply body
on stdin. End input with a single `.` line.

JSON output shape:

```json
{
  "status": "ok",
  "action": "reply",
  "uid": 42,
  "folder": "Sent",
  "destination": null,
  "recipients": ["alice@example.com"],
  "message": "Reply sent"
}
```

## `search`

Search messages using server-side IMAP search.

```bash
email search [OPTIONS] [QUERY...]
```

Arguments:

| Argument | Required | Description |
|---|---:|---|
| `QUERY` | No | Free-text body query. Multiple words are joined with spaces |

Options:

| Option | Values | Default | Description |
|---|---|---:|---|
| `--folder`, `-f` | text | `defaults.inbox` or `INBOX` | Folder to search |
| `--from` | text | none | Sender address or name |
| `--to` | text | none | Recipient address or name |
| `--subject` | text | none | Subject contains |
| `--since` | `YYYY-MM-DD` | none | Messages since this date |
| `--before` | `YYYY-MM-DD` | none | Messages before this date |
| `--unread` | flag | off | Only unread messages |
| `--flagged` | flag | off | Only flagged messages |
| `--larger` | integer KB | none | Messages larger than N KB |
| `--limit`, `-n` | integer | `50` | Maximum results |
| `--output`, `-O` | `text`, `json` | `text` | Select output format |
| `--help` | n/a | n/a | Show command help |

Examples:

```bash
email search invoice
email search --from boss@example.com --unread
email search --subject "Meeting" --since 2026-01-01
email search report --since 2026-01-01 --before 2026-02-01
email search --flagged --folder Work
```

JSON output is an array of message summaries, with the same shape as `list`.

## `folders`

List available IMAP folders.

```bash
email folders [OPTIONS]
```

Options:

| Option | Values | Default | Description |
|---|---|---:|---|
| `--counts`, `-c` | flag | off | Show total/unread counts. This requires extra IMAP calls |
| `--output`, `-O` | `text`, `json` | `text` | Select output format |
| `--help` | n/a | n/a | Show command help |

Examples:

```bash
email folders
email folders --counts
email folders --output json
```

JSON output shape:

```json
[
  {
    "name": "INBOX",
    "flags": ["\\HasNoChildren"],
    "delimiter": "/",
    "total": 12,
    "unread": 3
  }
]
```

When `--counts` is omitted, `total` and `unread` are usually `null`.

## `manage move`

Move a message from one folder to another.

```bash
email manage move [OPTIONS] UID --to FOLDER
```

Arguments:

| Argument | Required | Description |
|---|---:|---|
| `UID` | Yes | IMAP UID of the message |

Options:

| Option | Values | Default | Description |
|---|---|---:|---|
| `--to`, `-t` | text | required | Destination folder |
| `--from`, `-f` | text | `defaults.inbox` or `INBOX` | Source folder |
| `--output`, `-O` | `text`, `json` | `text` | Select output format |
| `--help` | n/a | n/a | Show command help |

Examples:

```bash
email manage move 42 --to Archive
email manage move 42 --from Spam --to INBOX
```

JSON output shape:

```json
{
  "status": "ok",
  "action": "move",
  "uid": 42,
  "folder": "INBOX",
  "destination": "Archive",
  "recipients": [],
  "message": null
}
```

## `manage delete`

Delete a message.

```bash
email manage delete [OPTIONS] UID
```

Arguments:

| Argument | Required | Description |
|---|---:|---|
| `UID` | Yes | IMAP UID of the message |

Options:

| Option | Values | Default | Description |
|---|---|---:|---|
| `--folder`, `-f` | text | `defaults.inbox` or `INBOX` | Source folder |
| `--permanent` | flag | off | Add `\\Deleted` and expunge instead of moving to trash |
| `--output`, `-O` | `text`, `json` | `text` | Select output format |
| `--help` | n/a | n/a | Show command help |

Examples:

```bash
email manage delete 42
email manage delete 42 --folder Spam
email manage delete 42 --permanent
```

Without `--permanent`, the message is moved to `defaults.trash_folder` or
`Trash`.

## `manage flag`

Add the flagged/starred marker to a message.

```bash
email manage flag [OPTIONS] UID
```

Options:

| Option | Values | Default | Description |
|---|---|---:|---|
| `--folder`, `-f` | text | `defaults.inbox` or `INBOX` | Source folder |
| `--output`, `-O` | `text`, `json` | `text` | Select output format |
| `--help` | n/a | n/a | Show command help |

Example:

```bash
email manage flag 42
```

## `manage unflag`

Remove the flagged/starred marker from a message.

```bash
email manage unflag [OPTIONS] UID
```

Options are the same as `manage flag`.

Example:

```bash
email manage unflag 42
```

## `manage mark-read`

Mark a message as read.

```bash
email manage mark-read [OPTIONS] UID
```

Options are the same as `manage flag`.

Example:

```bash
email manage mark-read 42
```

## `manage mark-unread`

Mark a message as unread.

```bash
email manage mark-unread [OPTIONS] UID
```

Options are the same as `manage flag`.

Example:

```bash
email manage mark-unread 42
```

The flag commands return `ActionResult` JSON with the same general shape as
`manage move`, using action values such as `flag`, `unflag`, `mark-read`, and
`mark-unread`.
