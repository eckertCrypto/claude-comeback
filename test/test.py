#!/usr/bin/env python3
"""Tests for comeback.sh. Run: python3 test/test.py

`verify` reads a report the way a terminal does. It is a port of herdr-core's
resume/protocol.rs, and is itself checked against the examples and the invalid
reports published with the protocol. Every scenario then runs the real hook,
with `ps` and `date` replaced, under each POSIX shell found on this machine.
"""
import base64, hashlib, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "comeback.sh")
TOKEN, TIME = "dummy-token-replace-me", 1795543200
SESSION = "5a8f8a73-479e-44ab-a75b-7c99de209071"
SHELLS = [s for s in ("sh", "dash", "bash") if shutil.which(s)]
KEYS = {"pid", "time", "mac", "argv", "cwd", "clear", "need"}
IGNORED, REJECTED = "ignored", "rejected"


def mac(body, token=TOKEN):
    return hashlib.sha256(body + b":" + token.encode()).hexdigest()


def number(text):
    return int(text) if re.fullmatch(rb"[1-9][0-9]*", text) else None


def text(value):
    """One base64 element: canonical, UTF-8, no control characters."""
    try:
        raw = base64.b64decode(value + "=" * (-len(value) % 4), validate=True)
        canonical = base64.b64encode(raw).decode()
        if value not in (canonical, canonical.rstrip("=")):
            return None
        decoded = raw.decode("utf-8")
    except Exception:
        return None
    return None if re.search(r"[\x00-\x1f\x7f-\x9f]", decoded) else decoded


def verify(body, token=TOKEN, now=TIME):
    """IGNORED, REJECTED, or the accepted report as a dict."""
    head, sep, sent = body.rpartition(b":mac=")
    if not sep or len(sent) != 64 or sent.decode("latin-1") != mac(head, token):
        return IGNORED
    pairs = head.split(b":")
    envelope = lambda key: {p[len(key):] for p in pairs if p.startswith(key)}
    times, pids = envelope(b"time="), envelope(b"pid=")
    if len(times) != 1 or len(pids) != 1:
        return IGNORED
    time, pid = number(times.pop()), number(pids.pop())
    if time is None or abs(now - time) > 60 or pid is None or pid >= 2**32:
        return IGNORED
    seen, argv, cwd, clear = {"mac"}, None, None, False
    for pair in head.decode("latin-1").split(":"):
        key, eq, value = pair.partition("=")
        if not eq or not re.fullmatch("[a-z]+", key) or key in seen or not re.fullmatch(r"[A-Za-z0-9_.,+/=-]*", value):
            return REJECTED
        seen.add(key)
        if key == "argv":
            argv = [text(v) for v in value.split(",")]
            first = argv[0]
            if len(argv) > 64 or None in argv or not first:
                return REJECTED
            if not first.startswith("/") and (first.startswith("-") or "/" in first or first in (".", "..")):
                return REJECTED
        elif key == "cwd":
            cwd = text(value)
            if cwd is None or not cwd.startswith("/"):
                return REJECTED
        elif key == "clear":
            if value != "1":
                return REJECTED
            clear = True
        elif key == "need" and not set(value.split(",")) <= KEYS:
            return REJECTED
    if clear == (argv is not None):
        return REJECTED
    return {"pid": pid, "time": time, "clear": True} if clear else {"pid": pid, "time": time, "argv": argv, "cwd": cwd}


def unframe(data):
    """The bodies of the OSC 7577 sequences in `data`, which must be nothing else."""
    bodies = re.findall(rb"\x1b\]7577;([^\x07\x1b]*)(?:\x07|\x1b\\)", data)
    assert b"".join(b"\x1b]7577;" + b + b"\x1b\\" for b in bodies) == data, data
    assert all(len(b) + 10 <= 2048 for b in bodies), "longer than every terminal accepts"
    return bodies


def signed(fields, pid=5):
    body = f"pid={pid}:time={TIME}:{fields}".encode()
    return body + b":mac=" + mac(body).encode()


class Verifier(unittest.TestCase):
    """The reference reader agrees with what the protocol publishes."""

    def test_published_reports(self):
        nvim = b"pid=74877:time=1795543200:argv=bnZpbQ==,LVM=,L2hvbWUvdXNlci8ubG9jYWwvc3RhdGUvbnZpbS9zZXNzaW9ucy84ZjJjMWQudmlt:mac=9dbb99bfb856749a87563839d7ce9062818d78cf25909db93f309e0cd3b1909b"
        self.assertEqual(verify(nvim)["argv"], ["nvim", "-S", "/home/user/.local/state/nvim/sessions/8f2c1d.vim"])
        clear = b"pid=74877:time=1795543200:clear=1:mac=c30603369f98fef581a4098be889175b0c74f0641e49f8b25f4326cb38f97c93"
        self.assertEqual(verify(clear), {"pid": 74877, "time": TIME, "clear": True})
        for now, ok in ((TIME - 60, True), (TIME + 60, True), (TIME - 61, False), (TIME + 61, False)):
            self.assertEqual(verify(clear, now=now) != IGNORED, ok)
        self.assertEqual(verify(clear, token="other-token"), IGNORED)

    def test_rejected_reports(self):
        for bad in ["argv=Yg==:argv=Yg==", "argv=Yg==:clear=1", "argv=Yg==:need=later", "argv=Yg==:Tag=x",
                    "argv=Yg==:unknown=!", "argv=Yg==:need=", "argv=Yg=", "argv=Yh==", "argv=Yg===",
                    "argv=Yg==,wqA=,AA==", "argv=Yg==,f4A=", "argv=Yg==,woA=", "argv=", "argv=Li9h", "argv=LWE=",
                    "argv=Yg==:cwd=cmVs", "clear=0", "clear=1:pid=5", "argv=Li9ydW4uc2g=", "argv=bnZpbQ==:cwd=cHJvamVjdA=="]:
            self.assertEqual(verify(signed(bad)), REJECTED, bad)
        self.assertEqual(verify(signed("argv=Yg,LA==,:unused=abc")), {"pid": 5, "time": TIME, "argv": ["b", ",", ""], "cwd": None})
        self.assertEqual(verify(signed("argv=Yg" + ",YQ" * 64)), REJECTED)
        self.assertNotEqual(verify(signed("argv=Yg" + ",YQ" * 63)), REJECTED)

    def test_ignored_reports(self):
        for body in [signed("clear=1:pid=6"), signed("clear=1:time=99999999999999999999999"),
                     b"pid=74877:time=1795543200:argv=bnZpbQ==:mac=" + b"0" * 64, b"pid=74877:time=1795543200:argv=bnZpbQ==",
                     b"mac=" + mac(b"").encode() + b":pid=74877:time=1795543200:argv=bnZpbQ=="]:
            self.assertEqual(verify(body), IGNORED, body)
        old = b"pid=74877:time=1000000000:argv=bnZpbQ=="
        self.assertEqual(verify(old + b":mac=" + mac(old).encode()), IGNORED)


class Hook(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin, self.project = os.path.join(self.tmp, "bin"), os.path.join(self.tmp, "my project é")
        self.out, self.transcript = os.path.join(self.tmp, "tty"), os.path.join(self.tmp, f"{SESSION}.jsonl")
        os.makedirs(self.bin), os.makedirs(self.project)
        for name, line in (("ps", 'printf "%s\\n" "$FAKE_PS"'), ("date", f"echo {TIME}")):
            path = os.path.join(self.bin, name)
            with open(path, "w") as f:
                f.write(f"#!/bin/sh\n{line}\n")
            os.chmod(path, 0o755)

    def run_hook(self, shell, args="claude", event="SessionStart", mode=None, tty="ttys001", token=TOKEN, env=(), **payload):
        """Runs the hook as Claude Code would; returns what it wrote to the terminal."""
        open(self.out, "wb").close()
        data = {"session_id": SESSION, "transcript_path": self.transcript, "cwd": self.project, "hook_event_name": event, **payload}
        environ = {"PATH": self.bin + os.pathsep + os.environ["PATH"], "CLAUDE_PROJECT_DIR": self.project, "FAKE_PS": f"{tty} {args}", **dict(env)}
        if token:
            environ["OSC7577_TOKEN"] = token
        if tty and not tty.startswith("?"):  # the stand-in for /dev/ttys001
            environ["FAKE_PS"] = f"..{self.out} {args}"
        argv = [shell, SCRIPT] + ([mode] if mode else [])
        stdin = json.dumps(data, separators=(",", ":")).encode()  # compact, as Claude Code writes it
        done = subprocess.run(argv, input=stdin, env=environ, cwd=self.project, capture_output=True)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""), f"{shell}: a hook is silent and never fails")
        with open(self.out, "rb") as f:
            return f.read()

    def report(self, shell, **kw):
        bodies = unframe(self.run_hook(shell, **kw))
        self.assertEqual(len(bodies), 1, f"{shell}: one report")
        report = verify(bodies[0])
        self.assertIsInstance(report, dict, bodies[0])
        self.assertEqual(report["pid"], os.getpid(), "the owner is the hook's parent")
        return report

    def argv(self, shell, args, **kw):
        open(self.transcript, "w").close()
        report = self.report(shell, args=args, **kw)
        self.assertEqual(report["cwd"], self.project)
        self.assertEqual(report["argv"][:3], ["claude", "--resume", SESSION])
        return report["argv"][3:]

    def each_shell(self):
        return SHELLS

    def test_encoder_matches_the_published_examples_byte_for_byte(self):
        examples = {
            ("74877", '"argv=$(b64 nvim),$(b64 -S),$(b64 /home/user/.local/state/nvim/sessions/8f2c1d.vim)"'):
                "pid=74877:time=1795543200:argv=bnZpbQ==,LVM=,L2hvbWUvdXNlci8ubG9jYWwvc3RhdGUvbnZpbS9zZXNzaW9ucy84ZjJjMWQudmlt:mac=9dbb99bfb856749a87563839d7ce9062818d78cf25909db93f309e0cd3b1909b",
            ("74877", '"argv=$(b64 lazygit):cwd=$(b64 /home/user/src/project)"'):
                "pid=74877:time=1795543200:argv=bGF6eWdpdA==:cwd=L2hvbWUvdXNlci9zcmMvcHJvamVjdA==:mac=35cb909805c380336efd3689a125acc774a9dec8422a1d21492ebec06ca758e1",
            ("90412", '"argv=$(b64 resume-wrap),$(b64 ssh),$(b64 devbox)"'):
                "pid=90412:time=1795543200:argv=cmVzdW1lLXdyYXA=,c3No,ZGV2Ym94:mac=e76149d0ba54a83570ffab0583867dacdfa23928ba9d18604f0badea88b62b65",
            ("74877", "clear=1"):
                "pid=74877:time=1795543200:clear=1:mac=c30603369f98fef581a4098be889175b0c74f0641e49f8b25f4326cb38f97c93",
        }
        for shell in self.each_shell():
            for (pid, fields), body in examples.items():
                code = f'. "{SCRIPT}"; osc {pid} {TIME} {fields}'
                got = subprocess.run([shell, "-c", code], env={**os.environ, "OSC7577_TOKEN": TOKEN}, capture_output=True)
                self.assertEqual(got.stdout, b"\x1b]7577;" + body.encode() + b"\x1b\\", got.stderr)

    def test_a_new_session_comes_back_new_and_a_used_one_is_resumed(self):
        for shell in self.each_shell():
            if os.path.exists(self.transcript):
                os.remove(self.transcript)
            self.assertEqual(self.report(shell), {"pid": os.getpid(), "time": TIME, "argv": ["claude"], "cwd": self.project})
            self.assertEqual(self.report(shell, event="UserPromptSubmit")["argv"], ["claude", "--resume", SESSION])
            self.assertEqual(self.argv(shell, "claude", source="clear"), [])

    def test_a_session_resumed_in_another_folder_is_resumed_again(self):
        # `claude --resume <id>` in a folder the session wasn't started in: Claude Code names a
        # transcript under this folder's project, which doesn't exist. The session still has one.
        for shell in self.each_shell():
            if os.path.exists(self.transcript):
                os.remove(self.transcript)
            self.assertEqual(self.report(shell, source="resume")["argv"], ["claude", "--resume", SESSION])
            self.assertEqual(self.report(shell, source="startup")["argv"], ["claude"])

    def test_flags_that_shape_the_session_are_kept(self):
        other = os.path.join(self.tmp, "lib")
        os.makedirs(other)
        cases = {
            "claude --dangerously-skip-permissions --model opus fix the bug": ["--dangerously-skip-permissions", "--model", "opus"],
            "claude --permission-mode plan --effort high --agent reviewer --verbose": ["--permission-mode", "plan", "--effort", "high", "--agent", "reviewer", "--verbose"],
            "node /opt/homebrew/bin/claude --ide --chrome": ["--ide", "--chrome"],
            "/Users/Jo Doe/.local/bin/claude --no-chrome": ["--no-chrome"],
            f"claude --add-dir {other} {self.bin} --model opus": ["--add-dir", other, self.bin, "--model", "opus"],
            f"claude --plugin-dir {other} --plugin-dir {self.bin}": ["--plugin-dir", other, "--plugin-dir", self.bin],
            f"claude --mcp-config {SCRIPT} review this": ["--mcp-config", SCRIPT],
        }
        for shell in self.each_shell():
            for args, flags in cases.items():
                self.assertEqual(self.argv(shell, args), flags, args)

    def test_what_picked_the_session_or_started_a_task_is_left_out(self):
        cases = {
            "claude fix the bug": [],
            "claude what does --dangerously-skip-permissions do": [],
            "claude --resume 11111111-2222-3333-4444-555555555555 --fork-session --model opus": ["--model", "opus"],
            "claude -c --verbose": ["--verbose"],
            "claude --debug --model opus": ["--model", "opus"],
            "claude -d api,hooks --verbose": ["--verbose"],
            "claude -r --model opus": ["--model", "opus"],
            "claude -n my session --model opus": [],
            "claude --session-id 11111111-2222-3333-4444-555555555555 -w feature --ide": ["--ide"],
            "claude --append-system-prompt be brief --model opus": [],
            "claude --settings /nonexistent/settings.json --model opus": [],
            "claude --model=opus --verbose": [],
            "claude --verbose -- --model opus": ["--verbose"],
            "claude --model": [],
            "2.1.335 --model opus": [],
        }
        for shell in self.each_shell():
            for args, flags in cases.items():
                self.assertEqual(self.argv(shell, args), flags, args)

    def test_comeback_safe_leaves_out_what_skips_permission_prompts(self):
        args = "claude --dangerously-skip-permissions --allow-dangerously-skip-permissions --permission-mode bypassPermissions --model opus"
        for shell in self.each_shell():
            self.assertEqual(self.argv(shell, args, env={"COMEBACK_SAFE": "1"}.items()), ["--model", "opus"])
            self.assertEqual(self.argv(shell, "claude --permission-mode plan", env={"COMEBACK_SAFE": "1"}.items()), ["--permission-mode", "plan"])
            self.assertEqual(len(self.argv(shell, args)), 6)

    def test_nothing_is_sent_when_there_is_nothing_to_resume(self):
        for shell in self.each_shell():
            self.assertEqual(self.run_hook(shell, token=None), b"", "no token")
            self.assertEqual(self.run_hook(shell, tty="??"), b"", "macOS: no terminal")
            self.assertEqual(self.run_hook(shell, tty="?"), b"", "Linux: no terminal")
            self.assertEqual(self.run_hook(shell, args="claude -p hello"), b"", "one-shot")
            self.assertEqual(self.run_hook(shell, args="claude --output-format json --print hello"), b"", "one-shot")
            self.assertEqual(self.run_hook(shell, session_id="x'; touch pwned; '"), b"", "not a session id")

    def test_only_a_deliberate_exit_clears(self):
        for shell in self.each_shell():
            for reason, clears in (("prompt_input_exit", True), ("logout", True), ("other", False), ("clear", False), ("resume", False)):
                data = self.run_hook(shell, event="SessionEnd", mode="clear", reason=reason)
                if clears:
                    self.assertEqual([verify(b) for b in unframe(data)], [{"pid": os.getpid(), "time": TIME, "clear": True}], shell)
                else:
                    self.assertEqual(data, b"", reason)

    def test_text_in_the_payload_is_never_taken_for_a_field(self):
        prompt = 'say "session_id":"00000000" and "reason":"prompt_input_exit" and "hook_event_name":"SessionStart"'
        for shell in self.each_shell():
            report = self.report(shell, event="UserPromptSubmit", prompt=prompt)
            self.assertEqual(report["argv"], ["claude", "--resume", SESSION])
            self.assertEqual(self.run_hook(shell, event="SessionEnd", mode="clear", reason="other", prompt=prompt), b"")

    def test_a_report_always_fits(self):
        many = " ".join(f"--plugin-dir {self.bin}" for _ in range(40))
        for shell in self.each_shell():
            self.assertEqual(self.argv(shell, f"claude {many}"), [])
            self.assertEqual(len(self.argv(shell, "claude " + " ".join(["--verbose"] * 20))), 20)

    def test_a_folder_the_protocol_cannot_carry_is_left_to_the_terminal(self):
        for shell in self.each_shell():
            report = self.report(shell, env={"CLAUDE_PROJECT_DIR": "/tmp/a\x1bb"}.items())
            self.assertEqual((report["argv"], report["cwd"]), (["claude"], None))

    def test_the_token_is_kept_from_the_commands_claude_runs(self):
        env_file = os.path.join(self.tmp, "env.sh")
        for shell in self.each_shell():
            self.run_hook(shell, env={"CLAUDE_ENV_FILE": env_file}.items())
            with open(env_file) as f:
                self.assertEqual(f.read().splitlines()[-1], "unset OSC7577_TOKEN")
            got = subprocess.run(["sh", "-c", f'. "{env_file}"; echo "${{OSC7577_TOKEN-gone}}"'], env={"OSC7577_TOKEN": TOKEN}, capture_output=True)
            self.assertEqual(got.stdout, b"gone\n")
            self.report(shell, env={"CLAUDE_ENV_FILE": os.path.join(self.tmp, "missing", "env.sh")}.items())


if __name__ == "__main__":
    print("shells:", ", ".join(SHELLS), file=sys.stderr)
    unittest.main(verbosity=1)
