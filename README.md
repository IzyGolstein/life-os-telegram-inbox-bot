# Telegram Inbox Bot

Telegram Inbox Bot принимает текст, голосовые, картинки, видео, документы и аудио из Telegram и сохраняет каждое сообщение в отдельный Git-репозиторий inbox. Сервер не хранит постоянную копию inbox-репозитория: на каждое сообщение бот делает временный partial clone, пишет файлы, делает commit/push и удаляет временную директорию.

Start with the short server checklist: [SERVER_QUICKSTART.md](docs/SERVER_QUICKSTART.md).

If Codex should configure the server for you, use temporary key-based access: [TEMP_ACCESS_FOR_CODEX.md](docs/TEMP_ACCESS_FOR_CODEX.md).

## Three Repositories

```text
telegram-inbox-bot
  code, README, systemd service, .env.example

life-os-telegram-inbox
  queue/       short summaries waiting for Codex
  raw/         original Telegram files and text captures
  processed/   items moved after Codex review

life-os
  final projects, notes, decisions, tasks, context packs
```

Flow:

```text
Telegram message
  -> telegram-inbox-bot on the server
  -> temporary clone of life-os-telegram-inbox
  -> queue/YYYY-MM-DD/<item_id>/summary.md
  -> queue/YYYY-MM-DD/<item_id>/metadata.json
  -> raw/YYYY-MM-DD/<item_id>/<original_file>
  -> git commit && git push
  -> temporary clone is deleted
  -> Codex later reads inbox and moves structured output into life-os
```

The bot does not transcribe voice messages and does not call paid APIs. Voice is stored as the original Telegram `.ogg` file. `/login` writes a short-lived 6-digit Review UI code to `REVIEW_UI_AUTH_CODES_PATH`.

Each queued item has a short human-readable `summary.md` and a structured `metadata.json`. The JSON includes Telegram ids, `media_group_id`, reply/forward/edit metadata, text and caption entities, and media-specific fields for voice, audio, photo, video, and document messages.

To discover your Telegram user id without third-party bots, start the bot and send `/whoami`.

For Review UI login, allowed Telegram users can send `/login`. The bot replies with a 6-digit one-time code that expires after 10 minutes and is kept only in bot process memory.

## Server Storage Model

Persistent files on the server:

- bot repository;
- `.env`;
- Python virtualenv;
- systemd unit and logs.

Temporary files per message:

- downloaded Telegram attachment;
- shallow/partial clone of `life-os-telegram-inbox`.

After a successful push, temporary files are deleted. If push fails, the bot tells you to resend later. This keeps the server small, but GitHub or your Git remote stores the full raw history.

## Install

Create a private Git repository for the bot, for example:

```bash
git@github.com:IzyGolstein/telegram-inbox-bot.git
```

Create a second private Git repository for data:

```bash
git@github.com:IzyGolstein/life-os-telegram-inbox.git
```

Initialize the data repository with at least one commit:

```bash
mkdir life-os-telegram-inbox
cd life-os-telegram-inbox
git init
mkdir queue raw processed
touch queue/.gitkeep raw/.gitkeep processed/.gitkeep
git add .
git commit -m "Initialize telegram inbox"
git branch -M main
git remote add origin git@github.com:IzyGolstein/life-os-telegram-inbox.git
git push -u origin main
```

On the server, use a dedicated user:

```bash
sudo useradd --system --create-home --shell /bin/bash telegram-inbox
sudo mkdir -p /opt/telegram-inbox-bot
sudo chown -R telegram-inbox:telegram-inbox /opt/telegram-inbox-bot
sudo -iu telegram-inbox
git clone git@github.com:IzyGolstein/telegram-inbox-bot.git /opt/telegram-inbox-bot
cd /opt/telegram-inbox-bot
python3 -m venv .venv
.venv/bin/pip install -U pip
.venv/bin/pip install -e .
cp .env.example .env
```

Edit `.env`.

## Telegram Setup

1. Open `@BotFather`.
2. Run `/newbot`.
3. Copy the token into `BOT_TOKEN`.
4. Send a message to your bot from your account.
5. Get your Telegram user id via a trusted helper bot or Telegram client tooling.
6. Put it into `ALLOWED_TELEGRAM_IDS`.

Example:

```env
BOT_TOKEN=123456:replace_me
ALLOWED_TELEGRAM_IDS=123456789
INBOX_REPO_SSH_URL=git@github.com-inbox:IzyGolstein/life-os-telegram-inbox.git
INBOX_REPO_BRANCH=main
MAX_FILE_MB=50
TIMEZONE=Europe/Moscow
```

## SSH Deploy Keys

Use a dedicated key for the inbox data repository under the `telegram-inbox` user. It needs write access because the bot pushes commits.

```bash
sudo -iu telegram-inbox
ssh-keygen -t ed25519 -f ~/.ssh/life-os-telegram-inbox -C "telegram-inbox-bot"
cat ~/.ssh/life-os-telegram-inbox.pub
```

Add the public key in GitHub:

```text
life-os-telegram-inbox -> Settings -> Deploy keys -> Add deploy key -> Allow write access
```

Add SSH config on the server:

```sshconfig
Host github.com-inbox
  HostName github.com
  User git
  IdentityFile ~/.ssh/life-os-telegram-inbox
  IdentitiesOnly yes
```

Then use this URL in `.env`:

```env
INBOX_REPO_SSH_URL=git@github.com-inbox:IzyGolstein/life-os-telegram-inbox.git
```

If the bot code repository is private, use a separate read-only deploy key or your normal server GitHub key to clone `telegram-inbox-bot`.

## Run Locally

```bash
cd /opt/telegram-inbox-bot
.venv/bin/python -m telegram_inbox_bot
```

Send the bot:

- text;
- photo;
- video;
- document;
- voice.

Expected result in `life-os-telegram-inbox`:

```text
queue/2026-05-09/20260509_213005_123456789_77/summary.md
queue/2026-05-09/20260509_213005_123456789_77/metadata.json
raw/2026-05-09/20260509_213005_123456789_77/voice_<id>.ogg
```

## systemd

Copy the unit:

```bash
sudo cp deploy/systemd/telegram-inbox-bot.service /etc/systemd/system/telegram-inbox-bot.service
sudo systemctl daemon-reload
sudo systemctl enable telegram-inbox-bot
sudo systemctl start telegram-inbox-bot
sudo systemctl status telegram-inbox-bot
```

Logs:

```bash
journalctl -u telegram-inbox-bot -f
```

## Codex Evening Workflow

At the end of the day, clone or pull both repositories locally:

```bash
git clone git@github.com:IzyGolstein/life-os-telegram-inbox.git
git clone git@github.com:IzyGolstein/life-os.git
```

Codex should:

1. read `life-os-telegram-inbox/queue/`;
2. inspect each `summary.md`;
3. fetch/open the linked file in `raw/` only when needed;
4. classify the item as question, research idea, business idea, project note, or task;
5. ask whether it belongs to a new project or an existing project;
6. write the final structured note into `life-os`;
7. move the inbox item from `queue/` and `raw/` to `processed/YYYY-MM-DD/<item_id>/`;
8. commit both repositories.

Do not put raw Telegram media directly into the main `life-os` repository unless you explicitly want that artifact to live there.

## Limits

Git is acceptable for a private raw inbox with moderate files. For very large videos or heavy media, Git history will grow quickly. Keep `MAX_FILE_MB` conservative and use this as a capture buffer, not a media archive.
