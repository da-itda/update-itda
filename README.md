<h1 align="center">update-itda</h1>

<p align="center"><b>Update Claude Code, Codex CLI and your Homebrew or winget apps with one command, then restart the running sessions so the update takes effect. Same conversation, same permissions.</b></p>

<p align="center">
  <a href="#install"><strong>Install</strong></a> ·
  macOS · Windows ·
  <a href="https://herdr.dev">herdr</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="README.ko.md">한국어</a>
</p>

<p align="center">
  <img src=".github/readme/demo.webp" width="100%" alt="Three terminal panes. On the right, update-itda upgrades Homebrew packages, updates Claude Code from 2.1.348 to 2.1.352 and Codex from 0.178.0 to 0.179.0, and lists the sessions still on the old version. After Enter, the Claude Code pane and the Codex pane on the left restart one after the other on the new version with the same conversation. A third session that is working is skipped.">
</p>
<p align="center"><sub>Scripted demo with sample sessions. The messages on the right are the tool's own.</sub></p>

Type `update-itda`. It upgrades your packages, updates Claude Code and Codex, lists every session still running an old version, and restarts the idle ones in place with their conversation resumed.

It is one Python file with no dependencies.

## Why

Claude Code and Codex updates only apply to sessions started afterwards. If you keep several agents open, each one shows *restart to update*, and you have to exit it, find the conversation again with `--resume`, and retype its options.

- **Not only an updater.** `claude update` and `brew upgrade` install the new version. update-itda also moves your open sessions to it.
- **Permissions never widen.** A session comes back in the mode it is in *now*. If you started with `--dangerously-skip-permissions` and switched to plan mode, it returns in plan mode.
- **It leaves busy sessions alone.** Anything working, waiting for an answer or holding unsent text is skipped.

## What you get

- **One command for everything.** Homebrew on macOS or winget on Windows, then Claude Code, Codex CLI and open sessions.
- **The same conversation.** Each session is reopened by its exact ID, not by "the last one".
- **The same layout.** Panes are never closed. Splits, pane labels and herdr agent names stay.
- **The same options.** Allowed tools, `--add-dir`, MCP config, `-c` settings and more are kept. The old prompt is not sent again.
- **A dry run.** `--check` shows what would happen and changes nothing.
- **A way back.** Sessions restart one at a time. If one does not return, the rest are left alone and the recovery command is in `~/.update-itda/log.txt`.

Missing something? The step is skipped, not failed:

| You have | Packages | Claude Code and Codex | Restart sessions |
|---|---|---|---|
| Homebrew or winget, and [herdr](https://herdr.dev) | ✅ | ✅ | ✅ |
| No Homebrew or winget | skipped | ✅ | ✅ with herdr |
| No herdr | ✅ | ✅ | skipped |

## Install

You need Python 3.9 or newer.

**macOS**

```sh
mkdir -p ~/.local/bin
curl -fsSL https://raw.githubusercontent.com/da-itda/update-itda/main/update_itda.py -o ~/.local/bin/update-itda
chmod +x ~/.local/bin/update-itda
```

**Windows** (PowerShell)

```powershell
$bin = "$HOME\.local\bin"
New-Item -ItemType Directory -Force $bin | Out-Null
Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/da-itda/update-itda/main/update_itda.py -OutFile "$bin\update_itda.py"
Set-Content "$bin\update-itda.cmd" '@py -3 "%~dp0update_itda.py" %*'
```

Then look before you run it:

```sh
update-itda --check
```

Run the same install commands again to get a newer update-itda. To uninstall, delete those files and the `.update-itda` folder in your home folder.

## Usage

```sh
update-itda                          # packages, Claude Code, Codex, then sessions
update-itda --check                  # look only, change nothing
update-itda restart                  # restart sessions only
update-itda --yes                    # answer every question with its default
update-itda restart --pane w14:p1    # only this pane
update-itda restart --force          # also restart sessions that are up to date
update-itda lang ko                  # show messages in Korean from now on
```

On Windows the default for package upgrades is **no**, because the winget list often contains remote-access and sign-in tools. Answer `y`, or pick numbers such as `1 3 5-7`.

<details>
<summary><b>How to update Claude Code and Codex by hand</b></summary>

update-itda picks the command that matches how the tool was installed:

| Installed with | Claude Code | Codex CLI |
|---|---|---|
| Native installer or npm | `claude update` | `codex update` |
| Homebrew | `brew upgrade --cask claude-code` | `brew upgrade --cask codex` |
| winget | `winget upgrade Anthropic.ClaudeCode` | `winget upgrade OpenAI.Codex` |

Then, in every open session: exit, and run `claude --resume` or `codex resume`.

</details>

<details>
<summary><b>Which sessions are skipped</b></summary>

- Working, or waiting for your answer
- Unsent text in the input box, or a background task running (you can still select these by number)
- The running version is unknown, or newer than the installed one
- Started without a shell, so exiting would close the pane
- The conversation ID or permission mode is not certain, or the same conversation is open in several panes
- Started with its own account or server environment variables (checked on macOS only)

herdr, terminal apps, PowerShell, Python, Tailscale and OpenSSH are only reported, never upgraded, because replacing them mid-run can cut your connection.

</details>

## Troubleshooting

<details>
<summary><b><code>command not found: update-itda</code></b></summary>

`~/.local/bin` is not on your PATH. Run this, then open a new terminal.

macOS:

```sh
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

Windows (PowerShell):

```powershell
[Environment]::SetEnvironmentVariable("Path", "$HOME\.local\bin;" + [Environment]::GetEnvironmentVariable("Path", "User"), "User")
```

</details>

<details>
<summary><b>Claude Code still says "restart to update"</b></summary>

That session was skipped. `update-itda restart --check` shows the reason next to it. When it is idle, run `update-itda restart`.

</details>

<details>
<summary><b>A session did not come back</b></summary>

Its conversation is still saved. Open `~/.update-itda/log.txt` and run the last recovery command in that pane.

</details>

<details>
<summary><b>My sessions are not listed</b></summary>

Only Claude Code and Codex sessions inside [herdr](https://herdr.dev) can be restarted. Sessions in tmux, VS Code or a plain terminal are not seen.

</details>

<details>
<summary><b>"runs from another install location"</b></summary>

You have two copies of the tool and the session uses the other one. On Windows this also appears for npm installs. The session is left alone; restart it by hand.

</details>

<details>
<summary><b>Change the language</b></summary>

Messages are in English unless you choose otherwise. Korean is also available.

```sh
update-itda lang ko    # Korean from now on
update-itda lang en    # back to English
update-itda lang       # show the current language
```

`--lang ko` changes it for one run only. The `UPDATE_ITDA_LANG` environment variable (`en` or `ko`) wins over the saved choice. The choice is kept in `~/.update-itda/settings.json`.

</details>

Still stuck? [Open an issue](https://github.com/da-itda/update-itda/issues) with the output of `update-itda --check`. Remove project names you do not want to share.

## Status

Session restarts are tested on macOS and Windows with real Claude Code and Codex sessions. Homebrew upgrades are tested on macOS. Running winget upgrades and updating a Claude Code installed with Homebrew or winget are covered by the code but not yet tried on a real machine. Linux is untested.

## Privacy

update-itda has no telemetry and makes no network requests of its own; the updaters it calls do. To find the right conversation it reads Claude Code and Codex transcripts on your computer. Its log contains the recovery commands, including launch options, and stays in your home folder.

## License

[MIT](LICENSE). Not affiliated with Anthropic, OpenAI or herdr.
