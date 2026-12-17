#!/bin/sh
# Comeback: the OSC 7577 report Claude Code doesn't send yet. Runs as a hook.
#   comeback.sh        tell the terminal how to bring this session back
#   comeback.sh clear  tell it to forget, when the user quits on purpose
# Protocol: https://www.superlogical.com/rex/docs/build/program-resume
[ -n "$OSC7577_TOKEN" ] || exit 0  # no token: this terminal doesn't resume programs

b64() { printf %s "$1" | base64 | tr -d '\n'; }

# osc PID TIME FIELDS: one report. The token is hashed, never sent.
osc() {
  mac=$(printf '%s:%s' "pid=$1:time=$2:$3" "$OSC7577_TOKEN" | openssl dgst -sha256 -r) || return
  printf '\033]7577;pid=%s:time=%s:%s:mac=%s\033\\' "$1" "$2" "$3" "${mac%% *}"
}

# carry WORD...: the launch flags worth repeating, encoded into $flags. Words
# come from ps, which can't tell where an argument with spaces ends, so this
# reads known flags only and stops at the first word it can't place: a first
# prompt, or a flag that isn't listed. Fails for a one-shot run (-p).
carry() {
  flags= n=0 next= flag=
  case " $* " in *' -p '* | *' --print '*) return 1 ;; esac
  for a; do
    case $a in *[[:cntrl:]]*) break ;; esac
    case $next in
      value) next=
        [ "$COMEBACK_SAFE $flag $a" = "1 --permission-mode bypassPermissions" ] || keep "$flag" "$a"
        continue ;;
      path) [ -e "$a" ] || break; keep "$flag" "$a"; next=more; continue ;;
      more) case $a in -*) next= ;; *) [ -e "$a" ] || break; keep "$a"; continue ;; esac ;;
      skip) next=; case $a in -*) ;; *) continue ;; esac ;;
    esac
    case $a in
      --dangerously-skip-permissions | --allow-dangerously-skip-permissions) [ "$COMEBACK_SAFE" = 1 ] || keep "$a" ;;
      --chrome | --no-chrome | --ide | --verbose | --brief | --safe-mode | --restricted | --strict-mcp-config) keep "$a" ;;
      --model | --permission-mode | --agent | --effort | --setting-sources) next=value flag=$a ;;
      --settings | --plugin-dir | --mcp-config | --add-dir) next=path flag=$a ;;
      # These pick a session, name one or debug this run: read past them.
      -c | --continue | --fork-session) ;;
      -r | --resume | --session-id | -n | --name | -w | --worktree | -d | --debug) next=skip ;;
      *) break ;;
    esac
  done
}
keep() { for word; do flags="$flags,$(b64 "$word")" n=$((n + 1)); done; }

[ "${0##*/}" = comeback.sh ] || return 0  # sourced by the tests

exec 2> /dev/null  # a hook never prints
mode=$1
input=$(cat)
# Claude Code's own shells can't use this token: a command it runs must not register one of its own.
[ -z "$CLAUDE_ENV_FILE" ] || echo 'unset OSC7577_TOKEN' >> "$CLAUDE_ENV_FILE"
set -f
# The hook is exec'd, so its parent is the claude process: the one to bring back.
set -- $(ps -ww -o tty=,args= -p "$PPID")
case $1 in '' | \?*) exit 0 ;; esac  # not on a terminal: claude -p from a tool, an IDE, the SDK
tty=/dev/$1
# Claude Code keeps hook output, so the report goes to its terminal, in one write.
send() { osc "$PPID" "$(date +%s)" "$1" > "$tty"; }

if [ "$mode" = clear ]; then
  # A signal (shutdown, a closed terminal) says "other": that is when the record is needed.
  case $input in *'"reason":"prompt_input_exit"'* | *'"reason":"logout"'*) send clear=1 ;; esac
  exit 0
fi

id=${input#*'"session_id":"'}
id=${id%%'"'*}
case $id in '' | *[!0-9a-f-]*) exit 0 ;; esac
# A session that has no transcript yet can't be resumed: it comes back as a new one. A resumed
# session always has one, even where the path names a folder it wasn't started in.
file=${input#*'"transcript_path":"'}
file=${file%%'"'*}
case $input in *'"hook_event_name":"SessionStart"'*)
  case $input in *'"source":"resume"'*) ;; *) [ -e "$file" ] || id= ;; esac
esac

until [ $# = 0 ] || [ "${1##*/}" = claude ]; do shift; done  # past the program's name
[ $# = 0 ] || shift
carry "$@" || exit 0
dir=${CLAUDE_PROJECT_DIR:-$PWD}  # where the session started, not a folder it has moved into since
case $dir in /*[[:cntrl:]]* | [!/]*) cwd= ;; *) cwd=:cwd=$(b64 "$dir") ;; esac
# Every terminal accepts 2048 bytes and 64 arguments; past that, the flags go.
[ $((${#flags} + ${#cwd})) -le 1800 ] && [ "$n" -le 60 ] || flags=
send "argv=Y2xhdWRl${id:+,LS1yZXN1bWU=,$(b64 "$id")}$flags$cwd"
