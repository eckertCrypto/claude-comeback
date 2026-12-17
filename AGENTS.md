# Working on Comeback

Comeback is one hook script, `comeback.sh`, plus the manifests that make it a
Claude Code plugin. Keep it that way: POSIX `sh`, no dependencies beyond `ps`,
`base64` and `openssl`, and one-line comments only where a decision isn't
obvious.

## Rules from the owner

- No commit or pull request names an AI tool as author or co-author.
- Documentation changes in the same commit as the behaviour it describes. The
  README states what was measured: if you change the script, measure again.
- Never publish outside this repository without asking: no comments on
  anthropics/claude-code#112408 or on Herdr's issues, and no pull requests to
  herdrdev (they close them).
- Never test against the owner's herdr-core. No `hc server stop`, no
  `hc server restart`, no writing to terminals you didn't create. Use an
  isolated core: `HC_SESSION=<name>` with scratch `XDG_STATE_HOME`,
  `XDG_RUNTIME_DIR` and `XDG_CONFIG_HOME`, and unset `HC_TERMINAL_ID`,
  `HC_TERMINAL_SOCKET`, `HC_SCOPE` and `HC_SOCKET` first.
- Images are HTML in `docs/src`, rendered by `python3 docs/src/render.py` (all
  of them, or the ones named: `icon`, `hero`, `before`, `after`, `social`). It
  drives a headless WebKit (`wk`), never a visible browser, and needs Pillow.
  Every image has a transparent background, so look at it on dark and on
  white before committing. `docs/social.png` is the repository's social
  preview, which is uploaded by hand in the repository settings.
- The mark is a boomerang in warm colours (`#ffd564`, `#ff8a3c`, `#f0462f`) on
  the dark icon shape. The owner asked for colours that share nothing with
  Corners, his other app, which is blue and violet.
- The author's public name here is Gsubils.

## Checks

```sh
python3 test/test.py
claude plugin validate . --strict
```

A change to what users install needs a new `version` in
`.claude-plugin/plugin.json`: Claude Code keeps the installed copy until it
changes.

## What the script relies on

- Claude Code writes hook input as compact JSON (`"key":"value"`), and the
  script reads it with shell patterns. The tests use the same form.
- The hook command starts with `exec`, so the script's parent is the `claude`
  process. That pid is the owner in every report.
- `SessionEnd` reasons, tested on 2.1.335: `prompt_input_exit` and `logout` are
  deliberate, signals report `other`. Only the first two clear.
- `SessionStart` carries `source`: `startup`, `resume`, `clear` or `compact`.
  Its `transcript_path` is built from the current folder, so for a session
  resumed in another folder than it was started in it names a file that
  doesn't exist (seen on 2.1.351). With `source` `resume` the script keeps
  the id without looking for the file.
