# Temporary Server Access For Codex

Use this when you want Codex to configure the server without sharing a password in chat.

## 1. On Your Computer: Create A Temporary SSH Key

```bash
ssh-keygen -t ed25519 -f ~/.ssh/codex_server_setup -C "codex-server-setup"
```

This creates:

```text
~/.ssh/codex_server_setup      private key, do not share
~/.ssh/codex_server_setup.pub  public key, safe to put on the server
```

## 2. Log Into The Server Yourself

Use your normal SSH/password access:

```bash
ssh root@<server-ip>
```

or:

```bash
ssh <your-user>@<server-ip>
```

## 3. Create A Temporary User

If you are logged in as `root`:

```bash
adduser codex-setup
usermod -aG sudo codex-setup
```

If you are logged in as a sudo user:

```bash
sudo adduser codex-setup
sudo usermod -aG sudo codex-setup
```

## 4. Add The Public Key

On your computer, print the public key:

```bash
cat ~/.ssh/codex_server_setup.pub
```

On the server:

```bash
sudo mkdir -p /home/codex-setup/.ssh
sudo nano /home/codex-setup/.ssh/authorized_keys
```

Paste the public key into the file, save it, then run:

```bash
sudo chown -R codex-setup:codex-setup /home/codex-setup/.ssh
sudo chmod 700 /home/codex-setup/.ssh
sudo chmod 600 /home/codex-setup/.ssh/authorized_keys
```

## 5. Test Login From Your Computer

```bash
ssh -i ~/.ssh/codex_server_setup codex-setup@<server-ip>
```

If this logs in without asking for the server password, the setup is ready.

## 6. Send Codex Only This Command

```bash
ssh -i ~/.ssh/codex_server_setup codex-setup@<server-ip>
```

Do not send the server password. Do not send private keys in chat.

## 7. After Setup: Remove Access

When the bot is configured and tested, remove the temporary user:

```bash
sudo userdel -r codex-setup
```

If you prefer to keep the user, remove only the temporary key:

```bash
sudo rm /home/codex-setup/.ssh/authorized_keys
```

