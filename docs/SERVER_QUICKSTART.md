# Server Quickstart

This is the short setup path. The server runs only `telegram-inbox-bot`. It does not keep a permanent clone of `life-os-telegram-inbox` or `life-os`.

## 1. Prepare GitHub Repositories

Create at least the private inbox repository:

```text
IzyGolstein/life-os-telegram-inbox
```

The bot code repository is optional. It can be public, private, or skipped if you upload the code to the server directly.

If you create a bot code repository too, push the local repositories from your computer:

```bash
cd "/Users/alex/Documents/New project/telegram-inbox-bot"
git remote add origin git@github.com:IzyGolstein/life-os-telegram-inbox-bot.git
git push -u origin main

cd "/Users/alex/Documents/New project/life-os-telegram-inbox"
git remote add origin git@github.com:IzyGolstein/life-os-telegram-inbox.git
git push -u origin main
```

If you skip the bot code repository, upload the bot code to the server by archive or `scp`, then continue from the `.env` and systemd steps.

## 2. Create Telegram Bot

1. Open `@BotFather`.
2. Run `/newbot`.
3. Copy the token.
4. Get your Telegram user id.

## 3. Connect To Server

```bash
ssh <server-user>@<server-ip>
```

Create the service user:

```bash
sudo useradd --system --create-home --shell /bin/bash telegram-inbox
sudo mkdir -p /opt/telegram-inbox-bot
sudo chown -R telegram-inbox:telegram-inbox /opt/telegram-inbox-bot
```

The bot code repository is public. If you still clone it over SSH, give this server user read access to the bot repository:

```bash
sudo -iu telegram-inbox
ssh-keygen -t ed25519 -f ~/.ssh/telegram-inbox-bot -C "telegram-inbox-bot-code"
cat ~/.ssh/telegram-inbox-bot.pub
```

Add this public key to:

```text
IzyGolstein/life-os-telegram-inbox-bot
-> Settings
-> Deploy keys
-> Add deploy key
-> read-only access
```

Create `~/.ssh/config`:

```sshconfig
Host github.com-bot
  HostName github.com
  User git
  IdentityFile ~/.ssh/telegram-inbox-bot
  IdentitiesOnly yes
```

Clone only the bot repository:

```bash
git clone git@github.com-bot:IzyGolstein/life-os-telegram-inbox-bot.git /opt/telegram-inbox-bot
cd /opt/telegram-inbox-bot
python3 -m venv .venv
.venv/bin/pip install -U pip
.venv/bin/pip install -e .
cp .env.example .env
```

If the bot code was uploaded directly instead of cloned, run the same `python3 -m venv`, `pip install -e .`, and `.env` setup inside `/opt/telegram-inbox-bot`.

## 4. Give Bot Write Access To Inbox Repo

Still as `telegram-inbox`:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/life-os-telegram-inbox -C "telegram-inbox-bot"
cat ~/.ssh/life-os-telegram-inbox.pub
```

Add this public key to:

```text
IzyGolstein/life-os-telegram-inbox
-> Settings
-> Deploy keys
-> Add deploy key
-> Allow write access
```

Append this to `~/.ssh/config`:

```sshconfig
Host github.com-inbox
  HostName github.com
  User git
  IdentityFile ~/.ssh/life-os-telegram-inbox
  IdentitiesOnly yes
```

Trust GitHub's SSH host key for this service user:

```bash
ssh-keyscan -H github.com > ~/.ssh/known_hosts
chmod 600 ~/.ssh/known_hosts
```

Test access:

```bash
ssh -T git@github.com-inbox
```

## 5. Fill `.env`

Edit `/opt/telegram-inbox-bot/.env`:

```env
BOT_TOKEN=<token_from_botfather>
ALLOWED_TELEGRAM_IDS=<your_telegram_user_id>
INBOX_REPO_SSH_URL=git@github.com-inbox:IzyGolstein/life-os-telegram-inbox.git
INBOX_REPO_BRANCH=main
MAX_FILE_MB=50
TIMEZONE=Europe/Moscow
GIT_AUTHOR_NAME=Telegram Inbox Bot
GIT_AUTHOR_EMAIL=telegram-inbox-bot@example.invalid
REVIEW_UI_AUTH_CODES_PATH=/var/lib/life-os-review-ui/auth-codes.json
LOG_LEVEL=INFO
```

If you do not know your Telegram user id yet, start the bot and send:

```text
/whoami
```

The bot replies with your numeric Telegram user id. Put that number into `.env`:

```env
ALLOWED_TELEGRAM_IDS=<your_id>
```

Then restart:

```bash
sudo systemctl restart telegram-inbox-bot
```

If a bot token ever appears in logs or chat, revoke it in `@BotFather` and put the new token into `.env`.

Allowed users can request a Review UI login code from Telegram:

```text
/login
```

The bot replies with a 6-digit one-time code that expires after 10 minutes. Codes are kept only in process memory, so restarting the service invalidates pending codes.

## 6. Run As systemd

Exit back to your server user, then:

```bash
sudo cp /opt/telegram-inbox-bot/deploy/systemd/telegram-inbox-bot.service /etc/systemd/system/telegram-inbox-bot.service
sudo systemctl daemon-reload
sudo systemctl enable telegram-inbox-bot
sudo systemctl start telegram-inbox-bot
sudo systemctl status telegram-inbox-bot
```

Watch logs:

```bash
journalctl -u telegram-inbox-bot -f
```

## 7. Check

Send the bot a text message, photo, video, document, and voice message.

Expected result:

```text
IzyGolstein/life-os-telegram-inbox
  queue/YYYY-MM-DD/<item_id>/summary.md
  queue/YYYY-MM-DD/<item_id>/metadata.json
  raw/YYYY-MM-DD/<item_id>/<file>
```

The main `life-os` repository is not needed on the server. Codex uses it later on your local machine when processing the inbox.
