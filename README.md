# UNHINGED.EXE

A chaos bot for [MeshCore](https://github.com/meshcore-dev/MeshCore). It plugs into a companion radio over USB,
listens to the channels you allow, and answers with roasts, conspiracy theories, terrible inventions and bad advice.
It also does the everyday MeshCore jobs from one small web page: messages, DMs, contacts, channels, adverts and radio settings.

It starts as a **dry run**. It listens, decides and logs, but transmits nothing until you switch it to live.

## Try it now, no radio needed

```bash
python3 -m venv .venv && .venv/bin/pip install .
.venv/bin/unhinged demo        # whole app and panel on a fake radio; open the link it prints
.venv/bin/unhinged simulate    # scripted chat, showing why it answers or stays silent
.venv/bin/unhinged chat -p goblin --profanity 2
```

Needs Python 3.11 or newer.

## Install on a Raspberry Pi or Linux box

You need a MeshCore radio running **USB companion** firmware (not the BLE or repeater build).

```bash
sudo ./install.sh              # add --ai for the optional AI package
sudo systemctl stop unhinged
sudo unhinged doctor           # checks the radio, transmits nothing
sudo systemctl start unhinged
sudo unhinged panel-url        # private link to the panel
```

The panel only listens on the Pi itself. From another computer, open a tunnel first and then use the link:

```bash
ssh -L 8737:127.0.0.1:8737 pi@raspberrypi.local
```

Going live, step by step:

1. In the panel, under Channels, add `#unhinged-test` to the radio. The config already allows it at 100%.
2. Leave it in dry run for a while and read what it would have said.
3. Press **Go live**.
4. Raise the chance on busier channels only once the locals are laughing.

To update, run `install.sh` again. `sudo ./install.sh --uninstall` removes the program and keeps your config and data.

## Install on a Mac

```bash
./install-mac.sh               # add --ai for the optional AI package
```

This puts **UNHINGED** in your personal Applications folder (`~/Applications`): a normal Mac app with its own window and
Dock icon. Opening it starts the bot. Closing the window leaves the bot running; quitting the app stops it and frees the
radio. It does not start by itself at login, and it only works while the Mac is awake. Config and log are in
`~/.local/share/unhinged`. `./install-mac.sh --uninstall` removes the app. Building it needs Apple's command line tools
(`xcode-select --install`).

If another program is using the radio, the bot waits and connects when it is free.

## Posting with the bot's help

Press one of the buttons under the message box, such as **Conspiracy**. The bot writes a line into the box; press again
for another, edit it, then press **Send**. Writing one never transmits anything.

## Settings

Everything is explained in [config.example.toml](unhinged/config.example.toml). On a Pi the live copy is
`/etc/unhinged/config.toml`. Changes made in the panel or by DM are saved separately and win over the file.
`unhinged reset-overrides` forgets them.

| Personality | Setting | Personality | Setting |
|---|---|---|---|
| Absolute Menace | `menace` | Corporate Psychopath | `corporate` |
| Certified Village Idiot | `village_idiot` | Discount Einstein | `einstein` |
| Unhinged Philosopher | `philosopher` | Internet Goblin | `goblin` |
| Drunk Engineer | `drunk_engineer` | Maximum Chaos | `chaos` |
| Sarcastic Technician | `technician` | Randomized Personality | `random` |

Personality, profanity (0-3), reply chance and cooldown can be set per channel.
All the jokes are in [content.py](unhinged/content.py), one per line. Add your own.

## Commands on the mesh

Anyone: `!roast` `!wisdom` `!conspiracy` `!invent` `!motivate` `!fact` `!lesson` `!drama` `!help` `!optout` `!optin`

Admins, **by direct message only**: `!kill` `!mute` `!unmute` `!live` `!dry` `!status` `!mode goblin` `!profanity 2`
`!chance #unhinged-test 40`

Channel messages carry a plain-text name that anyone can type, so admin commands there are ignored. DMs are tied to a
key. Put your node's full public key in `admins`, and make sure your node and the bot's radio have each other as contacts.

`!kill` stops all transmissions, saves that state and ends the program. After a reboot it only listens, until
someone runs `sudo unhinged resume`. Use `!mute` for a pause you can undo over the air.

The radio itself still sends its own protocol traffic, such as DM acknowledgements. To silence that too, unplug it.

## How it stays welcome

- **Airtime budget**: at most 1% of any rolling hour, plus a gap between messages and a per-minute cap. Kept on disk,
  so restarting does not reset it. Every repeater in range repeats a channel message, so the real cost to the mesh is
  higher than the bot's own share.
- **Busy channel**: stays quiet when the radio hears a lot of traffic, unless spoken to.
- **Bot loops**: ignores bot-like names, replies faster than a human, repeated messages and echoes of itself, and
  benches anyone who goes back and forth too long. Each repeat doubles the bench.
- **Emergencies**: words like "mayday", "injured" or "suicidal" silence it on that channel for 30 minutes.
- **Filter**: slurs, threats, links and phone numbers are blocked in every bot message, AI-written ones included.
  Word filters are not perfect.
- **Nobody is the punchline twice**: roasts aim at the message, and the same person is not roasted again within 15
  minutes unless they ask.

Opt-outs on channels go by name, because that is all a channel message has. Someone who renames their node must opt out again.

Many local groups would rather keep bots off the default Public channel. Ask first, or set `enabled = false` for it.
Putting "bot" in the node's name is common courtesy.

## Message length

The firmware allows 160 **bytes** for `node name: message` together and silently cuts the rest. The bot aims for 144 and
goes lower if the node's name is longer than 14 bytes.

## AI replies (optional)

Set `enabled = true` under `[ai]`, install with `--ai`, and put `ANTHROPIC_API_KEY=...` in `/etc/unhinged/env`
(`sudo chmod 600` it). Message text and a few earlier lines from the channel are then sent to Anthropic; sender names
are not. Costs are capped by `daily_limit`. If the internet, the key or the reply is bad, a local joke is used.

## Troubleshooting

| Problem | Fix |
|---|---|
| "several USB devices found" | Set `radio.port` to the matching path in `/dev/serial/by-id/` |
| "no answer" | Wrong firmware (needs USB companion), or another program has the port open |
| Hears nothing | Radio settings differ from your local mesh |
| Hears but stays silent | The panel shows the reason beside every message |
| "Permission denied" by hand | `sudo usermod -aG dialout $USER`, then log in again |

Logs: `journalctl -u unhinged -f`

## Development

```bash
.venv/bin/pip install -e '.[dev]' && .venv/bin/pytest
```

Tests run the real `meshcore` library against [fakenode.py](unhinged/fakenode.py), a fake radio that speaks the companion protocol.

`radio.py` connection and recovery · `bot.py` decisions, loop guard, transmit gate · `brain.py` + `content.py` jokes ·
`safety.py` filter · `ai.py` optional API · `web.py` + `panel.html` panel · `store.py` saved state
