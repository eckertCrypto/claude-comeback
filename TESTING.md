# Testing

## The automatic tests

```sh
python3 test/test.py
```

They need Python 3 and nothing else. They cover the encoder (byte for byte
against the examples published with the protocol), the reports a terminal must
reject, which flags come back, when the note is erased, and that the hook
prints nothing and never fails. Each scenario runs the real `comeback.sh` in
every POSIX shell found on the machine.

## The one test only you can do: restart your Mac

This takes five minutes, most of them waiting for the Mac.

### Before

1. Install the plugin and check your versions:

   ```sh
   claude plugin list | grep comeback
   hc --version          # 0.1.23 or later
   ```

2. In Herdr, open **new** panes for this test. A pane has a resume token only
   if it was created by herdr-core 0.1.23 or later. Check in each one:

   ```sh
   echo ${OSC7577_TOKEN:+has a token}
   ```

   A pane that prints nothing was created before the update. It gets a token
   the next time Herdr restores it, so it works from the second restart on.

3. Start the `claude` sessions for this test now. A session that was already
   running when the plugin was installed doesn't have its hooks, and reports
   nothing until it is started again.

4. Set up four panes:

   | Pane | What to do | What it tests |
   |---|---|---|
   | A | `cd` to a project, run `claude`, send a message | A conversation |
   | B | Another folder, `claude --model sonnet`, send a message | A flag comes back |
   | C | `claude`, and type nothing | A session with nothing to resume |
   | D | `claude`, send a message, then `/exit` | Quitting on purpose |
   | E | Another folder, `claude --resume <id of pane A's session>`, type nothing | A session resumed where it wasn't started |

5. Optional: see the notes Herdr holds. Expect one line each for A, B, C and
   E, and none for D.

   ```sh
   grep -o '"argv":\["claude"[^]]*\]' ~/.local/state/herdr-core/default/terminals.json
   ```

### Restart

Apple menu, then Restart. Log in and open Herdr.

### After

| Pane | What you should see |
|---|---|
| A | Claude Code, in the same conversation and the same folder |
| B | The same, with Sonnet as the model |
| C | Claude Code with a new, empty session, in the same folder |
| D | A shell. Claude Code is not started |
| E | Claude Code, in pane A's conversation, in pane E's folder |

No pane should show stray characters, and none should start Claude Code twice.

A pane whose folder Claude Code doesn't remember as trusted, such as your home
folder, shows the trust question first. That is Claude Code starting, not an
error.

Tested on 03/12/2026 with Herdr (herdr-core 0.1.23) on macOS 27.2: a session
in the home folder came back in its conversation after a real restart.

### If a pane comes back as a shell

- Did it have a token before the restart (step 2)?
- Was `claude` started after the plugin was installed (step 3)?
- Was a message sent in it? Pane C comes back new, never resumed.
- Look at what the core says: `tail -50 ~/.local/state/herdr-core/default/core.log`.
- `claude --resume <id>` in that pane should still work by hand. The ID is the
  name of the newest file in `~/.claude/projects/<folder>/`.

## How the rest was tested

Everything except the restart was tested against a second, isolated herdr-core
(`HC_SESSION` with its own state folders), so no real terminal was touched:

- The core accepts the report and stores the command, with the `claude`
  process as its owner.
- Killing the core's holder process, which is what losing a terminal looks
  like, brings the pane back with `claude --resume <id>` and its flags, in its
  folder, in the same conversation.
- `/exit` removes the note within a second. `/clear`, `/resume` and compaction
  replace it. SIGTERM, SIGHUP and SIGINT leave it in place.
- 550,000 reports written to a pane while Claude Code drew a 1,200 line answer
  left no character on screen and no line out of order.
