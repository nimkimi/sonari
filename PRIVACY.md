# Sonari — Privacy Policy

_Last updated: 2026-09-08_

Sonari is a macOS accessibility plugin for Claude Code and Codex CLI that reads
agent output aloud so you can work eyes-free. This policy explains exactly what it
does — and does not do — with your data.

## The short version

**Ordinary narration and saved history stay on your Mac.** Sonari has no servers,
telemetry, analytics, or crash reporting.

Optional catch-up sends the selected session slice through that session's coding-agent
CLI using your subscription login. The coding-agent provider processes that request
under its own terms and privacy policy. Codex catch-up pins the observed model and
attached Codex auth root; an isolated temporary profile contains the subscription
credentials needed for that request and is removed afterward. Unsupported profiles,
missing credentials, or an explicit `summarizer: off` use a local digest instead.
Sonari does not use separate metered API keys for catch-up.

`sonari voices install` downloads the neural-voice runtime and model: Python packages
from PyPI and a voice model from GitHub. Setup and doctor also invoke the installed
Codex CLI's plugin/configuration commands when available.

## What Sonari processes

To speak agent output, Sonari receives Claude Code text through plugin hooks and
reads the exact Codex transcript path attached by native hooks — assistant prose, the options in multiple-choice questions, plan text, and
permission-prompt actions. That text is:

- processed **in memory** on your machine,
- handed to the built-in macOS `say` command to be spoken, and
- stored **only on your machine**: Sonari keeps recent spoken text in
  `~/.sonari/state.json` so a daemon restart doesn't lose output you haven't
  heard yet. Optional catch-up may send the selected slice as described above.

Sonari's components communicate over a **local socket** on your machine. Ordinary
narration does not send session content to external servers.

## What Sonari stores on your machine

Sonari keeps a few small local files under `~/.sonari/` (and LaunchAgent files under
`~/Library/LaunchAgents/`):

- `config.json` — your preferences (voice, speech rate, verbosity).
- `keymap.json` and `hotkeyd.resolved.json` — your global-hotkey bindings.
- `install.json` — local file paths and the install timestamp.
- `state.json` — **session content**: the verbatim text of what Sonari has
  spoken or has yet to speak, up to `history_cap` (200 by default) recent
  utterances per open session, plus a small per-session roster (your
  project-folder name and an assigned number, used for voice cues like
  "session two"). Kept so your unheard backlog survives a daemon restart.
  Stored locally; selected text may be used by optional catch-up. See below to
  delete it.
- `speechd.log`, `daemon.err.log`, `faulthandler.log`, `hotkeyd.log`,
  `daemon.fail_memo` — operational/diagnostic files only (startup messages,
  error tracebacks, native-crash dumps, and a restart-retry timestamp
  marker). They record what Sonari's process is doing, not what it speaks;
  the text Sonari narrates is persisted only in `state.json` by default (see
  "Optional diagnostic capture" below for the one opt-in exception).

- `spearcons/` — a cache of short rendered audio clips of your session labels
  (the project-folder name and its number), so Sonari can play them without
  re-synthesising each time. Same information as the roster above, in audio
  form. `sonari uninstall` does **not** remove this folder; delete
  `~/.sonari/spearcons/` yourself, or the whole `~/.sonari` folder.

The saved files themselves remain local. Optional catch-up sends selected session text,
not the saved history file, to the coding-agent provider.

## Optional diagnostic capture (off by default)

For troubleshooting, Sonari has an **opt-in** capture mode that is **disabled unless you
explicitly enable it** by setting the `SONARI_CAPTURE` environment variable to a folder path.
When enabled, it writes the raw hook payloads it receives (which include session content) to
that folder **on your machine**, to help diagnose problems. It is local-only and never
transmitted. Leave `SONARI_CAPTURE` unset to keep it off; delete the folder to remove any
captured files.

## No personal data, no tracking

Sonari does not collect personal information, does not use cookies or identifiers, does not
profile or track usage, and contains no analytics. Optional catch-up uses the
coding-agent provider as described above.

## Removing your data

Run `sonari uninstall`. If `state.json` holds saved transcript text, it asks
before deleting it — "Sonari saved transcript text from N sessions. Delete
it?" — and if you don't answer (no terminal attached, or you decline), it
defaults to **keeping** that file, so an unattended uninstall can never
destroy data you didn't agree to lose. To skip the prompt: `sonari uninstall
--purge-transcripts` deletes `state.json` immediately, and `sonari uninstall
--keep-transcripts` keeps it. Either way, `config.json` and `keymap.json`
(your settings) are always preserved so they survive a reinstall. To remove
everything, including any kept transcript text, delete the `~/.sonari/`
folder, or delete `state.json` alone at any time.

## Changes to this policy

Any changes will be committed to this file in the project repository, with the "Last updated"
date above revised accordingly.

## Contact

Questions about privacy? Open an issue at
<https://github.com/nimkimi/sonari/issues> or email hakimi.nima1@gmail.com.
