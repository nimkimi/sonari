# Sonari

Sonari is a small resident macOS app that reads your Claude Code sessions aloud, in order, so you can work without looking at the screen. It plays a distinct sound the moment a session needs you: a question, a plan to review, a permission prompt. It is one Swift binary with no third-party packages.

Claude Code sends its events to Sonari over local HTTP hooks. Sonari turns them into one speech queue, one voice, and a handful of global keys.

## Requirements

- macOS 14 or later.
- A Swift 6 toolchain. The Xcode Command Line Tools are enough; full Xcode is not required.
- Claude Code with HTTP hooks.

## Install

Build the binary. The script compiles with `swiftc` directly and prints the output path.

```sh
scripts/build.sh /tmp/sonari-build/sonari
```

`swift build -c release` works too and puts the binary at `.build/release/sonari`. Then install it:

```sh
/tmp/sonari-build/sonari install
```

`install` copies the binary to `~/.sonari/bin/sonari`, creates a config file and a private token, writes a LaunchAgent (`com.sonari`) and links `~/.local/bin/sonari`. Make sure `~/.local/bin` is on your `PATH`. It never edits your Claude Code settings.

Claude Code sends the token with each hook. When Sonari starts, it hands the token to your login session, so apps opened after that, the Claude app included, get it on their own. The login session forgets it at logout, so this happens on every login: an app that opens before Sonari has started, such as one macOS reopens at login, misses it until you restart that app. `sonari doctor` checks it, and the dead-man hook says "token missing" when a session lacks it.

Shells that do not inherit it, such as an ssh session, need the token from your shell profile:

```sh
export SONARI_TOKEN="$(cat ~/.sonari/token)"
```

Print the hook block and merge it into the `hooks` section of `~/.claude/settings.json`:

```sh
sonari hooks
```

If you run Claude Code's sandbox, an HTTP hook may only reach hosts listed in `sandbox.network.allowedDomains`. Add this entry. `sonari hooks` prints it as well.

```json
"127.0.0.1:47780"
```

Restart Claude Code, then check the setup:

```sh
sonari doctor
```

`doctor` reads the app, your settings and the last hook of each kind, and speaks one verdict. Run it outside the sandbox; inside it, it can only tell you to do that.

## Keys

All chords are global and need no privacy permission. Each one has a CLI twin with the same name, and every one answers with a sound or a short sentence.

| Chord | Does |
|---|---|
| ⌃⌘S | `hush`: stop speaking and drop the rest of the current turn. Ends when you jump, ask for the decision, or submit a prompt. |
| ⌃⌘M | `stop`: mute everything. Text keeps queuing; unmuting reads what waited, in order. Decisions still announce while muted. |
| ⌃⌘← | `back`: read the last reply again from the sentence before. |
| ⌃⌘→ | `skip`: skip the sentence playing. |
| ⌃⌘↑ | `replay`: read the last reply again from its start. |
| ⌃⌘J | `jump`: move to the next session with something waiting. |
| ⌃⌘D | `decision`: read the oldest waiting question, plan or permission. |
| ⌃⌘W | `where`: say what each session is doing. |
| ⌃⌘= | `faster`: 25 words per minute faster. |
| ⌃⌘- | `slower`: 25 words per minute slower. |
| ⌃⌘V | `mode`: cycle Full, Finals, Alerts. |

To rebind a chord, set its name in `keys` in `~/.sonari/config.json`, for example `"keys": {"hush": "ctrl+opt+f1"}`. A chord needs at least one of `ctrl`, `opt`, `shift`, `cmd` plus one key: a letter, a digit, `=`, `-`, `f1` to `f20`, or `left`, `right`, `up`.

## Modes

- **Full** reads every sentence as it streams, and announces decisions.
- **Finals** reads only the final message of each turn, and announces decisions.
- **Alerts** reads nothing. Decisions play their sound only; press ⌃⌘D to hear one.

A mode change applies from each session's next turn.

## CLI

`sonari <command>`:

| Command | Does |
|---|---|
| `say "text"` | Speak through the queue. |
| `status` | Sessions, engine, voice. |
| `hush`, `stop`, `back`, `skip`, `replay`, `jump`, `decision`, `where` | Same as the chords. |
| `faster`, `slower` | Rate, 25 wpm a step. |
| `rate N` | Rate in words per minute, 100 to 400. Default 200. |
| `mode [full\|finals\|alerts]` | Set the mode; with no value, cycle. |
| `voice [name]` | List voices, or set one and hear it. |
| `install`, `uninstall` | Set up or remove the app. |
| `hooks` | Print the hook block, the export line and the sandbox entry. |
| `doctor` | Check the app, hooks, last hooks, last utterance and chords, and that apps get the token. It also warns if Sonari 0.x agents are still loaded. |
| `ping` | The dead-man check the hooks run. Always exits 0. |
| `version` | Print the version. |

`sonari daemon` is the resident app; the LaunchAgent runs it. `--shadow`, `--real-speech`, `--port` and `--capture` are for testing.

## How it works

Claude Code posts each hook event to `127.0.0.1:47780`. The listener is loopback only. It checks a 32-byte token, the `Host` header and the absence of an `Origin` header before it reads a body, so a web page cannot talk to it. The token is in the environment of every app opened after Sonari starts, so any program you run can send it; the worst such a program can do is make Sonari speak or press its controls. The reply goes back at once and is always empty: Sonari never answers a permission or a question for you.

A pure core turns events into one state machine: `reduce(state, input)` returns a new state and a list of effects. The shell runs the effects: speak, stop, play a sound, set a timer. Because there is one queue and one voice, speech never overlaps, and nothing cuts speech except you or your own Esc in that session.

Speech uses two engines, best first: AVSpeech, then `/usr/bin/say`. macOS hides Siri voices from AVSpeech, so when your system voice is one, NSSpeechSynthesizer goes first. At start Sonari speaks a self-test line. If an engine does not start, or finishes without audio, Sonari steps down to the next one. A Bluetooth keep-alive plays silence while sessions are live, so a sleeping headset does not swallow the first word.

Two guards cover the cases where hooks would fail silently. `sonari ping` runs from the SessionStart and Stop hooks and sounds an alarm if the app is down. A hang watchdog aborts a stuck app so launchd restarts it. Sonari keeps no conversation text on disk; the only persisted state is `~/.sonari/config.json`.

## Uninstall

```sh
sonari uninstall
```

This removes the link, the LaunchAgent and the binary, and takes the token out of your login session. Your config and token stay in `~/.sonari`. Delete that folder, the hook block in `~/.claude/settings.json` and the `SONARI_TOKEN` line in your shell profile to remove everything.

## Development

- `scripts/test-core.sh` compiles and runs all `SonariCore` tests directly with `swiftc`. It needs no SwiftPM and works in a sandbox.
- `swift test -Xswiftc -plugin-path -Xswiftc /Library/Developer/CommandLineTools/usr/lib/swift/host/plugins/testing` runs the full suite, including the shell tests, with SwiftPM.
- `scripts/gates.sh <base>` is the merge gate against a base commit. It fails on any code that raises, focuses or scripts a window, runs the core tests, and checks that each new or changed core test file fails on the base.
- `scripts/shadow.sh [binary]` starts the built binary under a throwaway `HOME` and drives it over a real socket: hooks, controls, install and uninstall, restarts and the dead-man hook. It never touches an installed Sonari.

## License

MIT. See [LICENSE](LICENSE).
