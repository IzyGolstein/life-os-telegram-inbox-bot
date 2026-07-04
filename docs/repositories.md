# Repository Linking Plan

## Repositories

`telegram-inbox-bot`

- Purpose: application code.
- Lives on: local machine, GitHub, server.
- Server access: read-only GitHub access is enough after deployment, or the code can be uploaded directly without GitHub.
- Secrets: none committed; `.env` only on server.

`life-os-telegram-inbox`

- Purpose: raw incoming messages and processing queue.
- Lives on: GitHub or another private Git remote.
- Server access: write deploy key.
- Contains: `queue/`, `raw/`, `processed/`. Each queued item has `summary.md` plus sibling `metadata.json`.

`life-os`

- Purpose: final knowledge base.
- Lives on: local machine and private remote.
- Server access: not required for the bot.
- Codex access: local evening processing.

## Why Three Repositories

The bot repo stays deployable and small. The inbox repo can grow with raw files and automatic commits. The main `life-os` repo stays curated and does not receive raw Telegram noise.

The bot code can be public because it must not contain tokens or private notes. The inbox repo must stay private because it stores raw Telegram messages and files.

## Server Wiring

The server only needs:

```text
/opt/telegram-inbox-bot
  .venv/
  .env
  src/
  README.md
```

The inbox repository is not kept there permanently. Every save operation creates a temporary clone under the OS temp directory and removes it after `git push`.

## Git Permissions

Use separate SSH identities:

```sshconfig
Host github.com-bot
  HostName github.com
  User git
  IdentityFile ~/.ssh/telegram-inbox-bot
  IdentitiesOnly yes

Host github.com-inbox
  HostName github.com
  User git
  IdentityFile ~/.ssh/life-os-telegram-inbox
  IdentitiesOnly yes
```

Then:

```bash
git clone git@github.com-bot:IzyGolstein/life-os-telegram-inbox-bot.git /opt/telegram-inbox-bot
```

and in `.env`:

```env
INBOX_REPO_SSH_URL=git@github.com-inbox:IzyGolstein/life-os-telegram-inbox.git
```

## Event Path

```text
Telegram update
  -> Python handler validates user_id
  -> handler puts payload into in-memory queue
  -> single worker downloads attachment
  -> worker clones inbox repo with --filter=blob:none --depth=1
  -> worker writes queue summary, metadata JSON, and raw file
  -> worker commits and pushes
  -> worker deletes temporary files
  -> bot replies with Saved to Git
```

The single worker avoids simultaneous `git push` races inside one bot process.
