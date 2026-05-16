# email for Hermes

Read, search, send, reply to, and manage email from Hermes through a bundled IMAP/SMTP CLI.

The skill supports listing and reading messages, searching mail, sending new messages, replying to existing messages, listing folders, moving messages, deleting messages, flagging messages, and marking messages read or unread.

## Installation

### Managed skill directory (via Hermes CLI)

```bash
hermes skills install nhranitzky/email-skill/email
```

> **Note:** If installation is blocked because this is a community source, review the source code and then install with:

```bash
hermes skills install nhranitzky/email-skill/email --force
```

### Custom directory (skills.external_dirs)

```bash
git clone https://github.com/nhranitzky/email-skill.git
```

Then add the cloned repository path, or its `email/` skill directory, to your Hermes `skills.external_dirs` configuration.

## Configuration

The CLI reads account and server settings from:

```text
~/.config/email/config.yaml
```

Set `EMAIL_CONFIG_FILE` only if you want to use a different config file:

```bash
EMAIL_CONFIG_FILE=/path/to/config.yaml
```

The config file defines the actual password environment variable under `password.env_var`. Set that environment variable in your Hermes environment, but do not put the password directly in prompts or skill files.

The bundled CLI is launched by the skill through:

```bash
${HERMES_SKILL_DIR}/scripts/bin/email
```

See `email/scripts/README.md` for the complete CLI reference and config format.

## License

MIT

## Creation

Created with the help of AI coding tool, but human reviewed and tested
