<p align="center">
  <img src="docs/icon.png" width="128" alt="Comeback icon">
</p>

<h1 align="center">Comeback</h1>

<p align="center">
  Restart your Mac. Claude Code picks up where it left off.<br>
  <sub>Claude Code plugin · macOS and Linux · one shell script, no dependencies · MIT</sub>
</p>

<p align="center">
  <img src="docs/hero.png" width="880" alt="A terminal window with three panes, each back in its own Claude Code conversation">
</p>

A reboot, a crash or a terminal update ends every `claude` process. Your panes
come back as empty shells, and you resume each conversation by hand.

Comeback is the OSC 7577 adapter Claude Code is missing. It makes Claude Code
tell the terminal how to start it again, so the terminal brings each pane back
into its own conversation, in its own folder.

<table>
  <tr>
    <th>Before</th>
    <th>After</th>
  </tr>
  <tr>
    <td><img src="docs/before.png" width="420" alt="A pane after a restart: an empty shell"></td>
    <td><img src="docs/after.png" width="420" alt="The same pane after a restart: Claude Code, back in its conversation"></td>
  </tr>
</table>

## What OSC 7577 is

The [Program Resume Protocol](https://www.superlogical.com/rex/docs/build/program-resume)
is a terminal escape sequence. A program sends the terminal the command that
restarts it, and after a restart the terminal runs that command in the same
pane. Pi and Crush send it, and OpenCode, Neovim and tmux do through plugins.
Claude Code doesn't yet ([anthropics/claude-code#112408](https://github.com/anthropics/claude-code/issues/112408)).

## Install

In Claude Code:

```
/plugin marketplace add eckertCrypto/claude-comeback
/plugin install comeback@comeback
```

If the original is installed, take it out first: it uses the same
marketplace name.

```
/plugin uninstall comeback@comeback
/plugin marketplace remove comeback
```

There is nothing to configure. Every session you start from then on reports
itself.

You need a terminal that implements OSC 7577 (see [Compatibility](#compatibility)).
In any other terminal Comeback does nothing.

## How it works

- **When a conversation starts or changes**, a hook tells the terminal: "if you
  lose me, run `claude --resume <session id>` in this folder". That covers a new
  session, `/clear`, `/resume` and compaction, and it's said again with every
  message you send.
- **When you quit on purpose**, a hook tells the terminal to forget it. When
  Claude Code is ended by something else, such as a shutdown, nothing is sent,
  so the note survives.
- **After the restart**, the terminal does the rest. Comeback isn't running
  then, and it never starts Claude Code itself.

A session you never typed in has nothing to resume, so it comes back as a new
session in the same folder. A session you open again with `claude --resume
<id>` (or `/resume`) has a conversation already, so it's reported from the
start, even in a folder it wasn't started in.

## When the note is erased

Claude Code tells its hooks why a session ends. This is what it reports, tested
on Claude Code 2.1.335 by sending each key and signal to a real session:

| What happens | Reason reported | The note |
|---|---|---|
| `/exit`, Ctrl+D twice, Ctrl+C twice | `prompt_input_exit` | Erased |
| `/logout` | `logout` | Erased |
| `/clear`, `/resume` | `clear`, `resume` | Replaced by the new session's |
| Compaction | none, the session goes on | Sent again |
| Shutdown, restart, a closed terminal, `kill` (SIGTERM, SIGHUP, SIGINT) | `other` | Kept |
| A crash, a power cut, `kill -9` | no hook runs | Kept |

`/logout` is the one row taken from Claude Code's documentation and not from a
test, because the test would have logged me out.

A terminal that watches its processes cleans up the rest. Herdr drops the note
two seconds after `claude` exits while the pane is still alive, so a `kill`
doesn't bring a session back later.

## What comes back

The session, its folder, and the launch flags that shape a session:

| Kept | Left out |
|---|---|
| `--model`, `--effort`, `--agent` | The first prompt |
| `--permission-mode`, `--dangerously-skip-permissions`, `--allow-dangerously-skip-permissions` | `--resume`, `--continue`, `--fork-session`, `--session-id`, `--name`, `--worktree`, `--debug` |
| `--settings`, `--setting-sources`, `--plugin-dir`, `--mcp-config`, `--strict-mcp-config`, `--add-dir` | `--print`: a one-shot run is never reported |
| `--chrome`, `--no-chrome`, `--ide`, `--verbose`, `--brief`, `--safe-mode`, `--restricted` | Every other flag |

The flags are read from the process list, which joins arguments with spaces. So
`claude "fix the bug"` and `claude fix the bug` look the same, and Comeback
can't tell where a value with spaces ends. It keeps the flags it knows, checks
that a path exists before keeping it, and stops reading at the first word it
can't place. A flag is sometimes lost that way. A prompt is never run twice.

**Flags that skip permission prompts come back too.** A resumed session waits
for you and does nothing until you type, so bringing it back in the mode you
chose restores a state and runs nothing. Those flags are read from the real
`claude` process, which nothing Claude runs can change. Rex, the terminal the
protocol comes from, keeps them by default as well. If you'd rather have every
session come back asking, set this where Claude Code starts, for example in
your shell profile:

```sh
export COMEBACK_SAFE=1
```

With it, `--dangerously-skip-permissions`, `--allow-dangerously-skip-permissions`
and `--permission-mode bypassPermissions` are left out.

## Privacy and security

- Everything is local. There is no network access, no telemetry and no file
  written outside Claude Code's own session folder.
- The terminal gives each pane a secret token (`OSC7577_TOKEN`). The token is
  only hashed. It never leaves the hook, and it isn't printed, logged or sent.
- The only command Comeback reports is `claude`, with a session ID that comes
  from Claude Code and the flags above. Nothing a model writes ends up in it.
- Commands that Claude runs with its Bash tool don't get the token, so they
  can't register a command of their own.

## Compatibility

| | |
|---|---|
| Claude Code | Tested on 2.1.335; the resume of a session in another folder on 2.1.351 |
| [Herdr](https://herdr.dev) | herdr-core 0.1.23 or later. Tested: the report is accepted, and a lost pane comes back in its conversation |
| [Rex](https://www.superlogical.com/rex) | Not tested. Its built-in rule for `claude --resume <uuid>` matches what Comeback reports |
| Other terminals and multiplexers | Any that implement OSC 7577 |
| macOS, Linux | Yes. It needs `sh`, `ps`, `base64` and `openssl`, which both ship with. BusyBox's `ps` is not enough: on Alpine, install `procps` |
| Windows | Not in this version |

## Already using Revive or another resume mod?

Turn off its Claude Code part, or a pane can be resumed twice: once by the
terminal and once by the mod. For [Revive](https://github.com/dmazlum/herdr-revive)
that means removing its `SessionStart` and `SessionEnd` hooks from
`~/.claude/settings.json`. Keep the mod for agents that don't report yet.

## Performance

Measured on a MacBook Air (M3) running macOS 27.

| | Measured |
|---|---|
| One report | ~20 ms |
| In a terminal without OSC 7577 | ~4 ms: it exits on its first line |
| Running in the background | Nothing. It runs when a session starts or ends, and when you send a message |
| Code | 83 lines of POSIX shell |

Claude Code keeps what a hook prints, so the report is written straight to the
terminal, in a single write. I wrote 550,000 reports to a pane while Claude Code
was drawing a long answer, and not one character showed up on screen.

## Uninstall

```
/plugin uninstall comeback@comeback
/plugin marketplace remove comeback
```

Nothing else is left behind.

## Notes

If Claude Code adds OSC 7577 itself, uninstall this. A program that reports for
itself does it better than a hook can: it can keep the token from everything it
starts, and time its reports with its own drawing.

Until then, a few limits are worth knowing:

- MCP servers and other hooks still inherit the token. The protocol trusts
  programs that run as you, and those already do.
- The protocol can't carry environment variables. A session started under a
  custom `CLAUDE_CONFIG_DIR` comes back only if your shell sets the same
  variable on its own.
- Whether and when a pane is resumed is the terminal's decision. A report is a
  hint.
- A session comes back the way `claude` starts in that folder. In a folder
  Claude Code doesn't remember as trusted, such as your home folder, it asks
  whether you trust it before it resumes.

## Tests

```sh
python3 test/test.py
```

The tests check the script byte for byte against the examples published with
the protocol, then run the real hook in every POSIX shell on the machine.
[TESTING.md](TESTING.md) has the one test a script can't do: restarting your Mac.

## This fork

A fork of [subils/Comeback](https://github.com/subils/Comeback) with one
change: a session opened with `claude --resume <id>` in a folder it wasn't
started in is reported from the start. The original reported it as a new
session until the first message, because Claude Code names its transcript
under the current folder's project, where the file isn't. Everything else is
the original's.

## License

MIT. See [LICENSE](LICENSE).

Made by [Gsubils](https://gsubils.com).
