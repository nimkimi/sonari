#!/bin/sh
# Lane C: shadow run of the built binary under a sacrificial HOME (unsandboxed:
# it binds a socket). Pass 1 records every sink; pass 2 (--real-speech) uses
# the real engines at volume 0. Never touches the live Sonari.
# Usage: scripts/shadow.sh [binary]   (SHADOW_ONLY=trust runs the trust pass alone)
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
BIN=${1:-$("$ROOT/scripts/build.sh" | tail -1)}
case "$BIN" in /*) ;; *) echo "shadow: binary path must be absolute" >&2; exit 2;; esac
FAIL=0
fail() { echo "FAIL: $*"; FAIL=1; }

run_pass() {  # $1 = label, $2 = config JSON, rest = extra daemon flags
  label=$1; config=$2; shift 2
  H=$(mktemp -d "${TMPDIR:-/tmp}/sonari-shadow.XXXXXX")
  mkdir -p "$H/.sonari"
  printf '%s' "$config" > "$H/.sonari/config.json"
  OUT="$H/out.ndjson"
  HOME="$H" "$BIN" daemon --shadow "$@" > "$OUT" 2> "$H/err.txt" &
  PID=$!
  i=0; while ! grep -q '"sink":"ready"' "$OUT" 2>/dev/null; do
    i=$((i+1)); [ $i -gt 100 ] && { fail "$label: app never became ready"; cat "$H/err.txt"; kill $PID; return; }
    sleep 0.1
  done
  PORT=$(cat "$H/.sonari/shadow"); TOKEN=$(cat "$H/.sonari/token")
  U="http://127.0.0.1:$PORT"
  code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

  # Wait for the self-test to settle before speaking.
  i=0; while ! grep -q '"sink":"settled"' "$OUT"; do i=$((i+1)); [ $i -gt 150 ] && break; sleep 0.1; done
  HOME="$H" "$BIN" say "Hello from the $label shadow run." || fail "$label: sonari say exited nonzero"

  # M2 done criterion over a real socket: two interleaved sessions, tool
  # events between batches, read complete and in order.
  # Wait for the say utterance to finish, so the voice is idle.
  hello_done() { python3 -c '
import json, sys
ls = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
ids = {l["id"] for l in ls if l["sink"] == "synth" and l["text"].startswith("Hello from")}
sys.exit(0 if any(l["sink"] == "signal" and l["id"] in ids and l["signal"].startswith("finished") for l in ls) else 1)' "$OUT"; }
  i=0; until hello_done; do i=$((i+1)); [ $i -gt 150 ] && break; sleep 0.1; done
  post() {  # $1 session, $2 folder, $3 event, rest: extra JSON fields
    s=$1; f=$2; e=$3; shift 3
    body="{\"hook_event_name\":\"$e\",\"session_id\":\"$s\",\"cwd\":\"/p/$f\"$*}"
    curl -s -o /dev/null -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' -d "$body" "$U/claude"
  }
  md() { printf ',"turn_id":"t1","message_id":"m1","index":%s,"final":%s,"delta":"%s"' "$1" "$2" "$3"; }
  post A web UserPromptSubmit
  post B api UserPromptSubmit
  post A web MessageDisplay "$(md 0 false 'Reading the code.\nThe bug is in\n')"
  post A web PostToolUse ',"tool_name":"Read"'
  post B api MessageDisplay "$(md 0 false 'Tests pass.\n')"
  post B api PreToolUse ',"tool_name":"Bash"'
  post A web MessageDisplay "$(md 1 false 'the token check.\n')"
  post B api MessageDisplay "$(md 1 true 'All green.\n')"
  post A web PostToolUse ',"tool_name":"Edit"'
  post A web MessageDisplay "$(md 2 true 'Fixed it')"
  post A web Stop ',"last_assistant_message":"Fixed it"'
  post B api Stop ',"last_assistant_message":"All green."'
  i=0; while ! grep -q '"text":"All green."' "$OUT" || [ "$(grep -c '"earcon":"done"' "$OUT")" -lt 2 ]; do
    i=$((i+1)); [ $i -gt 300 ] && break; sleep 0.1
  done

  # Request checks over a real socket.
  [ "$(code "$U/health")" = 403 ] || fail "$label: no token not 403"
  [ "$(code -H "X-Sonari-Token: $TOKEN" -H 'Origin: https://evil.example' "$U/health")" = 403 ] || fail "$label: origin not 403"
  [ "$(code -H "X-Sonari-Token: $TOKEN" -H "Host: localhost:$PORT" "$U/health")" = 403 ] || fail "$label: host not 403"
  [ "$(code -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: text/plain' -d '{"text":"x"}' "$U/say")" = 403 ] || fail "$label: text/plain not 403"
  [ "$(code -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' -H 'Transfer-Encoding: chunked' -d '{}' "$U/say")" = 411 ] || fail "$label: chunked not 411"
  [ "$(code -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' -d '{"hook_event_name":"Stop"}' "$U/claude")" = 200 ] || fail "$label: /claude not 200"
  [ "$(code -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' -d '{}' "$U/nope")" = 404 ] || fail "$label: unknown route not 404"
  head -c 9000000 /dev/zero | tr '\0' 'a' > "$H/big"
  [ "$(code -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' --data-binary @"$H/big" "$U/claude")" = 200 ] || fail "$label: oversize body not drained to 200"
  rm -f "$H/big"
  # A slow client is cut at the 2 s read deadline.
  start=$(date +%s)
  printf 'GET /health HTTP/1.1\r\n' | nc -w 5 127.0.0.1 "$PORT" > /dev/null 2>&1 || true
  [ $(( $(date +%s) - start )) -le 4 ] || fail "$label: slow client held past the deadline"

  # Reply latency.
  i=0; : > "$H/lat"
  while [ $i -lt 200 ]; do
    curl -s -o /dev/null -w '%{time_total}\n' -H "X-Sonari-Token: $TOKEN" "$U/health" >> "$H/lat"; i=$((i+1))
  done
  # /claude latency: 100 batches, then one Stop carrying a 300-line final text
  # (read in full, since that session never streamed); every reply body empty.
  : > "$H/clat"; i=0
  while [ $i -lt 100 ]; do
    printf '{"hook_event_name":"MessageDisplay","session_id":"L","cwd":"/p/lat","turn_id":"t","message_id":"m","index":%s,"final":false,"delta":"Line %s of a **long** answer with `code` and a [link](https://x.dev).\\n"}' $i $i > "$H/batch.json"
    curl -s -o "$H/cbody" -w '%{time_total}\n' -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' \
      --data-binary @"$H/batch.json" "$U/claude" >> "$H/clat"
    [ -s "$H/cbody" ] && fail "$label: /claude reply body not empty"
    i=$((i+1))
  done
  python3 -c 'import json; print(json.dumps({"hook_event_name":"Stop","session_id":"S","cwd":"/p/big","last_assistant_message":"\n".join(f"Line {i} has **bold**, `code`, a [link](https://x.dev/{i}) and _emphasis_." for i in range(300))}))' > "$H/stop.json"
  curl -s -o "$H/cbody" -w '%{time_total}' -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' \
    --data-binary @"$H/stop.json" "$U/claude" > "$H/cbig"
  [ -s "$H/cbody" ] && fail "$label: /claude reply body not empty"

  # Tool hooks carry whole payloads (PostToolUse fires for every tool, up to
  # the 8 MB cap) and Claude waits on each reply: 10 posts of each, timed.
  python3 - "$H" <<'PY'
import json, sys
h = sys.argv[1]
line = 'Line with "quotes", a \\ slash, a tab\t, unicode é and {braces} [1, 2].\n'
def text(n): return (line * (n // len(line) + 1))[:n]
base = {"hook_event_name": "PostToolUse", "session_id": "T", "cwd": "/p/tools", "tool_use_id": "toolu_T"}
def write(name, o):
    s = json.dumps(o); assert len(s) < 8 * 1024 * 1024, (name, len(s)); open(f"{h}/{name}.json", "w").write(s)
write("resp1", {**base, "tool_name": "Read", "tool_input": {"file_path": "/a"}, "tool_response": {"file": {"content": text(900_000)}}})
write("resp8", {**base, "session_id": "T8", "cwd": "/p/big8", "tool_name": "Read", "tool_input": {"file_path": "/a"}, "tool_response": {"file": {"content": text(7_200_000)}}})
write("write1", {**base, "tool_name": "Write", "tool_input": {"file_path": "/a", "content": text(900_000)}, "tool_response": {"type": "create"}})
o = json.load(open(f"{h}/write1.json")); del o["tool_response"], o["tool_use_id"]
write("permit1", {**o, "hook_event_name": "PermissionRequest"})
o = json.load(open(f"{h}/resp8.json")); del o["tool_response"], o["tool_use_id"]
write("permit8", {**o, "hook_event_name": "PermissionRequest"})
PY
  # The 8 MB PostToolUse must still resolve a small permission ask (status checks it).
  curl -s -o /dev/null -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' --data-binary @"$H/permit8.json" "$U/claude"
  : > "$H/tlat"
  # Then a permission ask with that 1 MB input, resolved by its PostToolUse.
  for f in resp1 resp8 write1 permit1 write1; do
    i=0; printf '%s %s' "$f" "$(wc -c < "$H/$f.json" | tr -d ' ')" >> "$H/tlat"
    n=10; [ $f = permit1 ] && n=1; grep -q '^permit1' "$H/tlat" && n=1
    while [ $i -lt $n ]; do
      printf ' %s' "$(curl -s -o "$H/cbody" -w '%{time_total}' -H 'Expect:' -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' \
        --data-binary @"$H/$f.json" "$U/claude")" >> "$H/tlat"
      i=$((i+1))
    done
    echo >> "$H/tlat"
    [ $f = permit1 ] && { HOME="$H" "$BIN" status > "$H/st-permit" || fail "$label: status failed"; }
  done

  # Idle CPU over 5 s.
  t0=$(ps -o time= -p $PID); sleep 5; t1=$(ps -o time= -p $PID)

  i=0; while ! grep -q "Hello from the $label" "$OUT" || [ "$(grep -c '"signal":"finished' "$OUT")" -lt 2 ]; do
    i=$((i+1)); [ $i -gt 100 ] && break; sleep 0.1
  done
  HOME="$H" "$BIN" status > "$H/status.txt" || fail "$label: status failed"
  kill $PID; wait $PID 2>/dev/null || true
  # A shadow run never hands its token to the login session: the app logs every launchctl call it makes.
  grep -q 'listening' "$H/Library/Logs/sonari.log" || fail "$label: no app log to check for setenv"
  grep -q 'launchctl setenv' "$H/Library/Logs/sonari.log" && fail "$label: a shadow run called launchctl setenv"
  echo "[$label] no launchctl setenv in the shadow run's log"

  python3 - "$OUT" "$H/lat" "$label" "$t0" "$t1" "$H/status.txt" "$H/clat" "$H/cbig" "$H/tlat" <<'PY' || FAIL=1
import json, sys
out, lat, label, t0, t1, status, clat, cbig, tlat = sys.argv[1:]
lines = [json.loads(l) for l in open(out) if l.strip()]
def secs(t):
    p = t.strip().split(":"); return float(p[0]) * 60 + float(p[1])
ok = True
synth = [l for l in lines if l["sink"] == "synth"]
settled = [l for l in lines if l["sink"] == "settled"]
signals = [l for l in lines if l["sink"] == "signal"]
said = [l for l in synth if l["text"].startswith("Hello from the")]
print(f"[{label}] settled: {settled[-1] if settled else None}")
for s in synth:
    sig = [x["signal"] for x in signals if x["id"] == s["id"]]
    print(f"[{label}] utterance {s['id']} tier={s['tier']} voice={s['voice']} text={s['text']!r} signals={sig}")
if not said:
    print(f"FAIL [{label}]: the say utterance never reached the synth"); ok = False
elif not any(x["id"] == said[0]["id"] and x["signal"].startswith("finished") for x in signals):
    print(f"FAIL [{label}]: the say utterance never finished"); ok = False
claude = [l for l in lines if l["sink"] == "claude"]
print(f"[{label}] /claude: {len(claude)} requests")
want = ["Reading the code.", "The bug is in the token check.", "Fixed it", "Session 2, api.", "Tests pass.", "All green."]
got = [s["text"] for s in synth if s["text"] in want]
print(f"[{label}] two sessions read: {got}")
if got != want:
    print(f"FAIL [{label}]: two interleaved sessions not read complete and in order"); ok = False
done = [l for l in lines if l["sink"] == "earcon" and l["earcon"] == "done"]
if len(done) != 3:  # the two sessions' Stops and the latency Stop
    print(f"FAIL [{label}]: expected 3 done earcons, got {len(done)}"); ok = False
v = sorted(float(x) * 1000 for x in open(lat) if x.strip())
p50, p99 = v[len(v) // 2], v[int(len(v) * 0.99) - 1]
cpu = secs(t1) - secs(t0)
print(f"[{label}] reply latency p50 {p50:.2f} ms, p99 {p99:.2f} ms; idle CPU {cpu:.2f} s over 5 s")
if p99 > 20: print(f"FAIL [{label}]: p99 over 20 ms"); ok = False
c = sorted(float(x) * 1000 for x in open(clat) if x.strip())
big = float(open(cbig).read()) * 1000
cp99 = c[int(len(c) * 0.99) - 1]
print(f"[{label}] /claude batch latency p50 {c[len(c) // 2]:.2f} ms, p99 {cp99:.2f} ms; 300-line Stop {big:.2f} ms")
if cp99 > 20 or big > 20: print(f"FAIL [{label}]: /claude over 20 ms"); ok = False
for row in open(tlat):
    name, size, *ts = row.split()
    t = sorted(float(x) * 1000 for x in ts)
    print(f"[{label}] /claude {name} ({int(size) / 1e6:.1f} MB) p50 {t[len(t) // 2]:.2f} ms, max {t[-1]:.2f} ms")
    if t[-1] > 20: print(f"FAIL [{label}]: /claude {name} over 20 ms"); ok = False
def line(path, label): return next((l for l in open(path) if f"{label} (" in l), "")
if not line(status, "big8") or "permission waiting" in line(status, "big8"):
    print(f"FAIL [{label}]: the 8 MB PostToolUse did not resolve its permission ask"); ok = False
if "permission waiting" not in line(f"{out.rsplit('/', 1)[0]}/st-permit", "tools") or "permission waiting" in line(status, "tools"):
    print(f"FAIL [{label}]: the 1 MB permission ask was not held and then resolved"); ok = False
print(f"[{label}] status:\n" + open(status).read())
sys.exit(0 if ok else 1)
PY
}

# A restart right after serving a request must bind the same fixed port again
# (server-closed connections sit in TIME_WAIT), and a second live app must not.
restart_pass() {
  H=$(mktemp -d "${TMPDIR:-/tmp}/sonari-shadow.XXXXXX"); P=47796
  start() { HOME="$H" "$BIN" daemon --shadow --port $P > "$H/$1.ndjson" 2>&1 & echo $!; }
  ready() { i=0; until grep -q '"sink":"\(ready\|bind-failed\)"' "$H/$1.ndjson" 2>/dev/null; do i=$((i+1)); [ $i -gt 100 ] && return; sleep 0.1; done; grep -o '"sink":"[a-z-]*"' "$H/$1.ndjson" | grep -m1 -o 'ready\|bind-failed'; }
  A=$(start a); [ "$(ready a)" = ready ] || { fail "restart: first app did not bind $P"; kill $A 2>/dev/null; return; }
  TOKEN=$(cat "$H/.sonari/token")
  for i in 1 2 3; do curl -s -o /dev/null -H "X-Sonari-Token: $TOKEN" "http://127.0.0.1:$P/health"; done
  B=$(start b); [ "$(ready b)" = bind-failed ] || fail "restart: a second live app bound the same port"
  kill $A; wait $A 2>/dev/null || true
  C=$(start c); [ "$(ready c)" = ready ] || fail "restart: an immediate restart could not bind $P (TIME_WAIT)"
  echo "[restart] second live app refused; immediate restart bound $P"
  kill $C 2>/dev/null; wait $C 2>/dev/null || true
}

# A question round trip, /ctl replies and the CLI twins, hotkey registration
# with throwaway chords (ctrl+opt+shift+F-keys and arrows, never the ctrl+cmd defaults; faster
# and slower share one so one registration is refused), keep-alive sink on.
ask_pass() {
  H=$(mktemp -d "${TMPDIR:-/tmp}/sonari-shadow.XXXXXX")
  mkdir -p "$H/.sonari"
  printf '%s' '{"voice":"Test Voice","keys":{"hush":"ctrl+opt+shift+f13","stop":"ctrl+opt+shift+f14","back":"ctrl+opt+shift+left","skip":"ctrl+opt+shift+right","replay":"ctrl+opt+shift+up","jump":"ctrl+opt+shift+f15","decision":"ctrl+opt+shift+f16","where":"ctrl+opt+shift+f17","faster":"ctrl+opt+shift+f19","slower":"ctrl+opt+shift+f19","mode":"ctrl+opt+shift+f20"}}' > "$H/.sonari/config.json"
  OUT="$H/out.ndjson"
  HOME="$H" "$BIN" daemon --shadow > "$OUT" 2> "$H/err.txt" &
  PID=$!
  waitfor() {  # $1 = fixed text in the recorder output, $2 = tenths of a second
    i=0; while ! grep -qF -- "$1" "$OUT"; do i=$((i+1)); [ $i -gt ${2:-100} ] && { fail "ask: never saw: $1"; return 1; }; sleep 0.1; done
  }
  waitfor '"sink":"ready"' || { kill $PID; return; }
  PORT=$(cat "$H/.sonari/shadow"); TOKEN=$(cat "$H/.sonari/token"); U="http://127.0.0.1:$PORT"
  waitfor '"sink":"settled"' 150
  hook() { curl -s -o "$H/body" -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' --data-binary @"$ROOT/Tests/Fixtures/claude/$1.json" "$U/claude"; if [ -s "$H/body" ]; then fail "ask: /claude reply body not empty for $1"; fi; }
  ctl() {  # $1 = verb, $2 = JSON body (default empty object)
    body=${2:-'{}'}
    curl -s -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' -d "$body" "$U/ctl/$1"
  }
  ctl_code() { curl -s -o /dev/null -w '%{http_code}' -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' -d "$2" "$U/ctl/$1"; }

  hook pre-tool-use-question
  waitfor 'Which paragraph?'
  where=$(ctl where)
  case "$where" in *"question waiting"*) ;; *) fail "ask: /ctl/where did not report the question: $where";; esac
  hook post-tool-use-question
  waitfor 'answered: Paragraph 1'
  hush=$(ctl hush)
  [ "$hush" = '{"said":"Quiet."}' ] || fail "ask: /ctl/hush said: $hush"
  rate=$(ctl rate '{"value":250}')
  [ "$rate" = '{"said":"250."}' ] || fail "ask: /ctl/rate said: $rate"
  [ "$(ctl_code rate '{"value":"fast"}')" = 400 ] || fail "ask: a bad rate is not 400"
  # The CLI twins print the same sentences.
  cli_where=$(HOME="$H" "$BIN" where) || fail "ask: sonari where failed"
  cli_mode=$(HOME="$H" "$BIN" mode finals) || fail "ask: sonari mode failed"
  [ "$cli_mode" = "Finals." ] || fail "ask: sonari mode said: $cli_mode"
  # The CLI's routing of rate and mode: a value is passed on, no value cycles, and the app judges a bad one.
  cli_rate=$(HOME="$H" "$BIN" rate 275) || fail "ask: sonari rate 275 failed"
  [ "$cli_rate" = "275." ] || fail "ask: sonari rate 275 said: $cli_rate"
  cli_cycle=$(HOME="$H" "$BIN" mode) || fail "ask: sonari mode (no value) failed"
  [ "$cli_cycle" = "Alerts." ] || fail "ask: sonari mode (no value) said: $cli_cycle"
  bad_rate=$(HOME="$H" "$BIN" rate fast 2>&1) && fail "ask: sonari rate fast exited zero"
  [ "$bad_rate" = "sonari: rate needs a number" ] || fail "ask: sonari rate fast said: $bad_rate"
  bad_mode=$(HOME="$H" "$BIN" mode loud 2>&1) && fail "ask: sonari mode loud exited zero"
  [ "$bad_mode" = "sonari: mode needs full, finals or alerts" ] || fail "ask: sonari mode loud said: $bad_mode"
  echo "[ask] where: $where"; echo "[ask] hush: $hush; rate: $rate; cli where: $cli_where; cli mode: $cli_mode; cli rate: $cli_rate; cli cycle: $cli_cycle"
  waitfor 'Alerts.'
  grep -q '"rate" : 275' "$H/.sonari/config.json" && grep -q '"mode" : "alerts"' "$H/.sonari/config.json" || fail "ask: rate and mode not persisted: $(cat "$H/.sonari/config.json")"
  kill $PID; wait $PID 2>/dev/null || true

  python3 - "$OUT" <<'PY' || FAIL=1
import json, sys
lines = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
ok = True
def first(pred):
    return next((i for i, l in enumerate(lines) if pred(l)), None)
ka = first(lambda l: l["sink"] == "keep-alive" and l["on"])
ear = first(lambda l: l["sink"] == "earcon" and l["earcon"] == "needsYou")
ann = first(lambda l: l["sink"] == "synth" and "Which paragraph?" in l["text"])
rec = first(lambda l: l["sink"] == "synth" and "answered: Paragraph 1" in l["text"])
print(f"[ask] sink order: keep-alive {ka}, needsYou earcon {ear}, announcement {ann}, receipt {rec}")
if None in (ka, ear, ann, rec) or not ka < ear < ann < rec:
    print("FAIL [ask]: expected keep-alive on, then the needsYou earcon, the announcement, the receipt"); ok = False
hk = [l for l in lines if l["sink"] == "hotkey"]
bad = [l["name"] for l in hk if not l["registered"]]
print(f"[ask] hotkeys: {len(hk)} tried, refused {bad}")
if len(hk) != 11 or bad != ["slower"]:
    print("FAIL [ask]: expected 11 tried and only slower refused"); ok = False
if first(lambda l: l["sink"] == "synth" and l["text"] == "Shortcut control option shift F19 is taken.") is None:
    print("FAIL [ask]: the refused chord was not spoken"); ok = False
if any(l["sink"] == "earcon" and l["earcon"] == "needsYou" for l in lines[ear + 1:]):
    print("FAIL [ask]: more than one needsYou earcon"); ok = False
sys.exit(0 if ok else 1)
PY
}

# Install and uninstall under a sacrificial HOME (files only, no launchctl),
# the hook block, doctor against fixture settings.json files, ping with the app
# down or untrusted, and the exit note and restart line over SIGTERM and SIGKILL.
trust_pass() {
  H=$(mktemp -d "${TMPDIR:-/tmp}/sonari-shadow.XXXXXX"); T="$ROOT/Tests/Fixtures/settings"
  UIDN=$(id -u); SVC="gui/$UIDN/com.sonari"
  # launchctl print is read-only: ours must not be loaded by this pass (it is the same before and after).
  loaded() { launchctl print "$SVC" > /dev/null 2>&1 && echo yes || echo no; }
  LOADED_BEFORE=$(loaded)
  # Decoys: a Sonari 0.x agent's plist, and a stranger in ~/.local/bin.
  mkdir -p "$H/.local/bin" "$H/Library/LaunchAgents"
  echo old-agent > "$H/Library/LaunchAgents/com.sonari.speechd.plist"
  echo other > "$H/.local/bin/other"
  decoys_ok() { [ "$(cat "$H/Library/LaunchAgents/com.sonari.speechd.plist")" = old-agent ] && [ "$(cat "$H/.local/bin/other")" = other ]; }

  # install: files, modes, plist content, no launchctl, no token in the output.
  HOME="$H" "$BIN" install > "$H/install.txt" 2>&1 || { fail "trust: install failed: $(cat "$H/install.txt")"; return; }
  A="$H/.sonari"
  [ "$(stat -f %Lp "$A/bin/sonari")" = 755 ] || fail "trust: binary mode $(stat -f %Lp "$A/bin/sonari")"
  [ "$(stat -f %Lp "$A/token")" = 600 ] || fail "trust: token mode $(stat -f %Lp "$A/token")"
  [ "$(stat -f %Lp "$A/config.json")" = 644 ] || fail "trust: config mode"
  [ "$(stat -f %Lp "$H/Library/LaunchAgents/com.sonari.plist")" = 644 ] || fail "trust: plist mode"
  [ "$(readlink "$H/.local/bin/sonari")" = "$A/bin/sonari" ] || fail "trust: link is $(readlink "$H/.local/bin/sonari")"
  [ "$(HOME="$H" "$A/bin/sonari" version)" = "$(HOME="$H" "$BIN" version)" ] || fail "trust: the installed copy does not run"
  python3 - "$H" <<'PY' || FAIL=1
import json, plistlib, sys
h = sys.argv[1]
p = plistlib.load(open(f"{h}/Library/LaunchAgents/com.sonari.plist", "rb"))
want = {"Label": "com.sonari", "ProgramArguments": [f"{h}/.sonari/bin/sonari", "daemon"], "KeepAlive": True, "ProcessType": "Interactive",
        "LimitLoadToSessionType": "Aqua", "StandardOutPath": f"{h}/Library/Logs/sonari.log",
        "StandardErrorPath": f"{h}/Library/Logs/sonari.log"}
if p != want:
    print(f"FAIL: trust: plist differs: {p}"); sys.exit(1)
PY
  TOKEN=$(cat "$A/token")
  [ ${#TOKEN} = 64 ] || fail "trust: token is not 64 hex"
  grep -q 'launchctl skipped' "$H/install.txt" || fail "trust: install did not say it skipped launchctl"
  grep -qF "$TOKEN" "$H/install.txt" && fail "trust: install printed the token"
  [ "$(loaded)" = "$LOADED_BEFORE" ] || fail "trust: install changed whether $SVC is loaded"
  decoys_ok || fail "trust: install touched a decoy"
  echo "[trust] install: files, modes and plist asserted; launchctl skipped; decoys untouched"

  # hooks: every header reads $SONARI_TOKEN and the token never appears.
  HOME="$H" "$BIN" hooks > "$H/hooks.txt" || fail "trust: hooks failed"
  grep -qF "$TOKEN" "$H/hooks.txt" && fail "trust: hooks printed the token"
  grep -q '"X-Sonari-Token" : "$SONARI_TOKEN"' "$H/hooks.txt" || fail "trust: hooks header is not \$SONARI_TOKEN"
  grep -qF 'export SONARI_TOKEN="$(cat ~/.sonari/token)"' "$H/hooks.txt" || fail "trust: hooks has no export line"
  grep -qF '"127.0.0.1:47780"' "$H/hooks.txt" || fail "trust: hooks has no sandbox entry"
  python3 - "$H/hooks.txt" <<'PY' || FAIL=1
import json, sys
t = open(sys.argv[1]).read()
block = json.loads(t[: t.index("\n\nexport")])["hooks"]
if len(block) != 15: print(f"FAIL: trust: {len(block)} events in the hook block"); sys.exit(1)
PY

  # A shadow app in the same HOME for doctor and ping.
  OUT="$H/out.ndjson"
  HOME="$H" "$BIN" daemon --shadow > "$OUT" 2> "$H/err.txt" & PID=$!
  i=0; until grep -q '"sink":"settled"' "$OUT" 2>/dev/null; do i=$((i+1)); [ $i -gt 150 ] && break; sleep 0.1; done
  grep -q 'restarted' "$OUT" && fail "trust: a first start spoke a restart line"
  [ -e "$A/running.shadow" ] || fail "trust: a running app has no run marker"
  [ ! -e "$A/running" ] || fail "trust: a shadow app wrote the real run marker"
  mkdir -p "$H/.claude"
  doctor() {  # $1 = fixture; the rest: env words. Prints the report; sets DOC_RC.
    cp "$T/$1" "$H/.claude/settings.json"; shift
    DOC_RC=0; env HOME="$H" "$@" "$BIN" doctor > "$H/doctor.txt" 2> "$H/doctor.err" || DOC_RC=$?
  }
  # The recorder finishes at once, so its self-test counts as silent: right after
  # boot the last utterance is failed. Doctor speaks its verdict, a heard line,
  # so the next doctor finds the last utterance ok.
  doctor complete.json
  grep -q '^FAIL  Last utterance: last utterance failed' "$H/doctor.txt" || fail "trust: a skipped self-test counted as heard: $(cat "$H/doctor.txt")"
  echo "[trust] doctor right after boot: the recorder's skipped self-test is a failed last utterance"
  sleep 0.3
  doctor complete.json
  cat "$H/doctor.txt" | sed 's/^/[trust] doctor complete: /'
  grep -q '^ok    Hooks: all 15 events' "$H/doctor.txt" || fail "trust: complete settings: hooks row not ok"
  grep -q '^ok    App: version' "$H/doctor.txt" || fail "trust: complete settings: app row not ok"
  grep -q '^ok    Last utterance' "$H/doctor.txt" || fail "trust: complete settings: last utterance row not ok"
  grep -q '^ok    Chords' "$H/doctor.txt" || fail "trust: complete settings: chords row not ok"
  # A sacrificial HOME's token is not the session's: never asked, never a warning.
  grep -q '^?     App token: not checked' "$H/doctor.txt" || fail "trust: app token row not unknown under a sacrificial HOME"
  # Sonari 0.x's agents are loaded on a machine that still has it, and not on a clean one: either is right.
  if grep -q '^warn  Sonari 0.x: Sonari 0.x still loaded' "$H/doctor.txt"; then
    tail -1 "$H/doctor.txt" | grep -qx 'Sonari needs attention: Sonari 0.x still loaded.' || fail "trust: verdict with Sonari 0.x loaded: $(tail -1 "$H/doctor.txt")"
  else
    grep -q '^ok    Sonari 0.x: not loaded' "$H/doctor.txt" && tail -1 "$H/doctor.txt" | grep -qx 'Sonari is healthy.' || fail "trust: healthy verdict missing: $(cat "$H/doctor.txt")"
  fi
  [ $DOC_RC = 0 ] || fail "trust: complete settings: doctor exit $DOC_RC"
  doctor missing-events.json
  grep -q '^FAIL  Hooks: hooks missing for' "$H/doctor.txt" || fail "trust: missing events not reported: $(cat "$H/doctor.txt")"
  [ $DOC_RC = 1 ] || fail "trust: missing events: doctor exit $DOC_RC, wanted 1"
  doctor literal-token.json
  grep -q '^FAIL  Hooks: .*token header not \$SONARI_TOKEN' "$H/doctor.txt" || fail "trust: literal token not reported: $(cat "$H/doctor.txt")"
  doctor wrong-port.json
  grep -q '^FAIL  Hooks: .*wrong hook URL' "$H/doctor.txt" || fail "trust: wrong port not reported: $(cat "$H/doctor.txt")"
  doctor complete.json SANDBOX_RUNTIME=1
  tail -1 "$H/doctor.txt" | grep -qx "Sonari doctor ran in the sandbox and can't see everything; rerun it outside." || fail "trust: sandbox verdict: $(tail -1 "$H/doctor.txt")"
  grep -q '^?     Sonari 0.x: not checked in the sandbox' "$H/doctor.txt" || fail "trust: sandbox Sonari 0.x row"
  # The verdict is spoken through the app.
  i=0; until grep -q '"text":"Sonari doctor ran in the sandbox' "$OUT"; do i=$((i+1)); [ $i -gt 50 ] && break; sleep 0.1; done
  grep -q '"sink":"synth".*"text":"Sonari needs attention: hooks missing for' "$OUT" || fail "trust: doctor did not speak its verdict through the app"
  grep -q '"sink":"synth".*"text":"Sonari doctor ran in the sandbox' "$OUT" || fail "trust: doctor did not speak the sandbox verdict"
  # And no settings.json write: the fixture is what we put there.
  cmp -s "$T/complete.json" "$H/.claude/settings.json" || fail "trust: doctor changed settings.json"

  # ping against a running app: silent with the right token, and spoken lines in a shadow run print.
  # Outside the sandbox and with no child marker, whatever this shell runs in; $2 adds one VAR=value.
  ping() {  # $1 = the SONARI_TOKEN to export, or UNSET
    if [ "$1" = UNSET ]; then env -u SONARI_TOKEN -u CLAUDE_CODE_CHILD_SESSION -u SANDBOX_RUNTIME HOME="$H" ${2:-} "$BIN" ping > "$H/ping.out" 2> "$H/ping.err"
    else env -u CLAUDE_CODE_CHILD_SESSION -u SANDBOX_RUNTIME HOME="$H" SONARI_TOKEN="$1" ${2:-} "$BIN" ping > "$H/ping.out" 2> "$H/ping.err"; fi
    PING_RC=$?
  }
  ping "$TOKEN" || true
  [ $PING_RC = 0 ] && [ ! -s "$H/ping.out" ] && [ ! -s "$H/ping.err" ] || fail "trust: ping with the right token was not silent"
  ping UNSET || true
  [ $PING_RC = 0 ] && [ ! -s "$H/ping.out" ] && grep -qx 'sonari ping: Sonari token missing' "$H/ping.err" || fail "trust: ping without a token: $(cat "$H/ping.err")"
  ping 0000 || true
  [ $PING_RC = 0 ] && [ ! -s "$H/ping.out" ] && grep -qx 'sonari ping: Sonari token is stale. Restart Claude.' "$H/ping.err" || fail "trust: ping with a stale token: $(cat "$H/ping.err")"
  # The sandbox marker does not silence it either (only a refused connect does).
  ping UNSET SANDBOX_RUNTIME=1 || true
  [ $PING_RC = 0 ] && [ ! -s "$H/ping.out" ] && grep -qx 'sonari ping: Sonari token missing' "$H/ping.err" || fail "trust: ping with SANDBOX_RUNTIME=1 was silenced: $(cat "$H/ping.err")"
  # The child marker does not silence it: Claude Code sets it in every hook command.
  ping UNSET CLAUDE_CODE_CHILD_SESSION=1 || true
  [ $PING_RC = 0 ] && [ ! -s "$H/ping.out" ] && grep -qx 'sonari ping: Sonari token missing' "$H/ping.err" || fail "trust: ping with CLAUDE_CODE_CHILD_SESSION=1 was silenced: $(cat "$H/ping.err")"
  ! ls "$A"/deadman*.stamp > /dev/null 2>&1 || fail "trust: a shadow ping stamped: $(ls "$A"/deadman*.stamp)"
  # SIGPIPE: ping whose stderr reader is gone still exits 0; clients that reset
  # before reading the reply do not kill the app.
  python3 - "$BIN" "$H" "$(cat "$A/shadow")" "$TOKEN" <<'PY' || FAIL=1
import os, socket, struct, subprocess, sys, time
binary, home, port, tok = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
r, w = os.pipe(); os.close(r)
env = {k: v for k, v in os.environ.items() if k not in ("SONARI_TOKEN", "CLAUDE_CODE_CHILD_SESSION", "SANDBOX_RUNTIME")} | {"HOME": home}
rc = subprocess.run([binary, "ping"], stderr=w, stdout=subprocess.DEVNULL, env=env).returncode
os.close(w)
if rc != 0: print(f"FAIL: trust: ping with a closed stderr exited {rc}"); sys.exit(1)
for i in range(20):
    for path, body in (("/claude", b'{"hook_event_name":"UserPromptSubmit","session_id":"P%d","cwd":"/p/pipe"}' % i), ("/ctl/status", b"{}")):
        s = socket.create_connection(("127.0.0.1", port))
        s.sendall(b"POST %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nX-Sonari-Token: %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
                  % (path.encode(), port, tok.encode(), len(body)) + body)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        s.close()
PY
  sleep 0.5
  kill -0 $PID 2>/dev/null || fail "trust: clients that reset killed the app"
  HOME="$H" "$BIN" status > /dev/null || fail "trust: the app does not answer after resetting clients"
  echo "[trust] SIGPIPE: ping with a closed stderr exits 0; the app outlives 40 resetting clients"

  # The app down, a shadow marker left behind: no shadow app answers, so this is
  # not a shadow run; ping asks the real port and acts normally. A fresh stamp
  # keeps it from sounding here: it must stay silent (no shadow print) and leave
  # the stamp as it was.
  kill $PID; wait $PID 2>/dev/null || true
  [ ! -e "$A/shadow" ] || fail "trust: a clean exit left the shadow marker"
  echo 1 > "$A/shadow"
  python3 -c 'import time; print(f"{time.time()} ", end="")' > "$A/deadman.stamp"
  STAMP=$(cat "$A/deadman.stamp")
  t0=$(python3 -c 'import time; print(time.time())')
  ping "$TOKEN" || true
  took=$(python3 -c "import time; print(round(time.time() - $t0, 2))")
  [ $PING_RC = 0 ] && [ ! -s "$H/ping.out" ] && [ ! -s "$H/ping.err" ] || fail "trust: ping with a stale marker: rc=$PING_RC $(cat "$H/ping.err")"
  [ "$(cat "$A/deadman.stamp")" = "$STAMP" ] || fail "trust: a throttled ping restamped"
  python3 -c "import sys; sys.exit(0 if $took < 1.0 else 1)" || fail "trust: ping took ${took}s with the app down"
  echo "[trust] ping: silent when trusted; prints token missing and stale in shadow; not silenced by the sandbox or child marker; a stale marker is not a shadow run (${took}s); stdout empty, exit 0"
  rm -f "$A/shadow" "$A/deadman.stamp"

  # Mute, queue text, SIGTERM -> the note; next start says it; SIGKILL -> the crash line.
  start() { HOME="$H" "$BIN" daemon --shadow > "$H/$1.ndjson" 2> "$H/$1.err" & PID=$!; i=0
    until grep -q '"sink":"settled"' "$H/$1.ndjson" 2>/dev/null; do i=$((i+1)); [ $i -gt 150 ] && break; sleep 0.1; done
    PORT=$(cat "$A/shadow"); TOKEN=$(cat "$A/token"); }
  start r1
  # The first app was ended cleanly: this start hears its note (nothing was unread).
  grep -q '"text":"Sonari restarted. Pending questions unknown until each session.s next event."' "$H/r1.ndjson" || fail "trust: no restart line after a clean kill: $(grep -o '"text":"[^"]*restarted[^"]*"' "$H/r1.ndjson")"
  HOME="$H" "$BIN" stop > /dev/null || fail "trust: sonari stop failed"
  U="http://127.0.0.1:$PORT"
  for e in UserPromptSubmit MessageDisplay; do
    body="{\"hook_event_name\":\"$e\",\"session_id\":\"R\",\"cwd\":\"/p/restart\",\"turn_id\":\"t1\",\"message_id\":\"m1\",\"index\":0,\"final\":true,\"delta\":\"One. Two. Three.\\n\"}"
    curl -s -o /dev/null -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' -d "$body" "$U/claude"
  done
  kill -TERM $PID; wait $PID 2>/dev/null || true
  [ -e "$A/exit-note.shadow.json" ] && [ ! -e "$A/running.shadow" ] || fail "trust: SIGTERM left note=$([ -e "$A/exit-note.shadow.json" ] && echo yes || echo no) marker=$([ -e "$A/running.shadow" ] && echo yes || echo no)"
  python3 - "$A/exit-note.shadow.json" <<'PY' || FAIL=1
import json, sys
n = json.load(open(sys.argv[1]))
if sorted(n) != ["sessions", "unread"] or n["sessions"] != 1 or n["unread"] < 3:
    print(f"FAIL: trust: exit note {n}"); sys.exit(1)
PY
  NOTE_UNREAD=$(python3 -c "import json; print(json.load(open('$A/exit-note.shadow.json'))['unread'])")
  start r2
  i=0; until grep -q '"text":"Sonari restarted\.' "$H/r2.ndjson"; do i=$((i+1)); [ $i -gt 100 ] && break; sleep 0.1; done
  grep -q "\"text\":\"Sonari restarted. Dropped $NOTE_UNREAD unread replies in 1 session; pending questions unknown until each session's next event.\"" "$H/r2.ndjson" \
    || fail "trust: restart line after SIGTERM: $(grep -o '"text":"[^"]*restarted[^"]*"' "$H/r2.ndjson")"
  [ ! -e "$A/exit-note.shadow.json" ] || fail "trust: the note outlived its start"
  # The restart line follows the startup line.
  python3 - "$H/r2.ndjson" <<'PY' || FAIL=1
import json, sys
t = [json.loads(l)["text"] for l in open(sys.argv[1]) if l.strip() and json.loads(l)["sink"] == "synth"]
a = next((i for i, x in enumerate(t) if x.startswith("Sonari ready")), None)
b = next((i for i, x in enumerate(t) if x.startswith("Sonari restarted")), None)
if a is None or b is None or not a < b: print(f"FAIL: trust: restart line order {t}"); sys.exit(1)
PY
  kill -KILL $PID; wait $PID 2>/dev/null || true
  [ -e "$A/running.shadow" ] || fail "trust: SIGKILL cleared the run marker"
  start r3
  i=0; until grep -q '"text":"Sonari restarted after a crash' "$H/r3.ndjson"; do i=$((i+1)); [ $i -gt 100 ] && break; sleep 0.1; done
  grep -q '"text":"Sonari restarted after a crash; anything unread is gone."' "$H/r3.ndjson" || fail "trust: crash line missing after SIGKILL"
  kill -TERM $PID; wait $PID 2>/dev/null || true
  start r4
  sleep 1; grep -q 'restarted' "$H/r4.ndjson" && grep -q 'after a crash' "$H/r4.ndjson" && fail "trust: a clean exit was taken for a crash"
  kill -TERM $PID; wait $PID 2>/dev/null || true
  echo "[trust] restart: SIGTERM note ($NOTE_UNREAD unread, 1 session) then the line after the startup line; SIGKILL then the crash line; a clean exit after that is not a crash"

  # SIGHUP and SIGINT end the app as SIGTERM does: exit 0, the note, no run marker, no shadow marker.
  for SIG in HUP INT; do
    start sig$SIG
    HOME="$H" "$BIN" stop > /dev/null || fail "trust: sonari stop failed before SIG$SIG"
    U="http://127.0.0.1:$PORT"
    for e in UserPromptSubmit MessageDisplay; do
      body="{\"hook_event_name\":\"$e\",\"session_id\":\"S\",\"cwd\":\"/p/signal\",\"turn_id\":\"t1\",\"message_id\":\"m1\",\"index\":0,\"final\":true,\"delta\":\"One. Two. Three.\\n\"}"
      curl -s -o /dev/null -H "X-Sonari-Token: $TOKEN" -H 'Content-Type: application/json' -d "$body" "$U/claude"
    done
    # A signal the app ignores must fail this pass, not hang it: the guard kills it after 5 s.
    kill -$SIG $PID; ( sleep 5; kill -KILL $PID 2>/dev/null ) > /dev/null 2>&1 & GUARD=$!
    SIG_RC=0; wait $PID 2>/dev/null || SIG_RC=$?
    kill $GUARD 2>/dev/null || true; wait $GUARD 2>/dev/null || true
    [ $SIG_RC = 0 ] || fail "trust: SIG$SIG ended the app with status $SIG_RC, wanted a clean exit"
    [ -e "$A/exit-note.shadow.json" ] && [ ! -e "$A/running.shadow" ] || fail "trust: SIG$SIG left note=$([ -e "$A/exit-note.shadow.json" ] && echo yes || echo no) marker=$([ -e "$A/running.shadow" ] && echo yes || echo no)"
    [ ! -e "$A/shadow" ] || fail "trust: SIG$SIG left the shadow marker"
    python3 - "$A/exit-note.shadow.json" "$SIG" <<'PY' || FAIL=1
import json, sys
try: n = json.load(open(sys.argv[1]))
except Exception as e: print(f"FAIL: trust: SIG{sys.argv[2]}: no readable exit note ({e})"); sys.exit(1)
if sorted(n) != ["sessions", "unread"] or n["sessions"] != 1 or n["unread"] < 3:
    print(f"FAIL: trust: SIG{sys.argv[2]}: exit note {n}"); sys.exit(1)
PY
  done
  echo "[trust] signals: SIGHUP and SIGINT exit 0 with the note, no run marker and no shadow marker"
  rm -f "$A/exit-note.shadow.json"

  # uninstall: exactly what install wrote; config and token stay; decoys stay.
  HOME="$H" "$BIN" uninstall > "$H/uninstall.txt" 2>&1 || fail "trust: uninstall failed: $(cat "$H/uninstall.txt")"
  grep -q 'launchctl skipped' "$H/uninstall.txt" || fail "trust: uninstall did not say it skipped launchctl"
  for f in "$H/.local/bin/sonari" "$H/Library/LaunchAgents/com.sonari.plist" "$A/bin"; do
    [ ! -e "$f" ] && [ ! -L "$f" ] || fail "trust: uninstall left $f"
  done
  [ -f "$A/token" ] && [ -f "$A/config.json" ] || fail "trust: uninstall removed the config or token"
  decoys_ok || fail "trust: uninstall touched a decoy"
  [ "$(loaded)" = "$LOADED_BEFORE" ] || fail "trust: uninstall changed whether $SVC is loaded"
  echo "[trust] uninstall: link, plist and binary removed; config, token and decoys kept; launchctl untouched"
}

if [ "${SHADOW_ONLY:-}" = trust ]; then
  trust_pass  # a mutation proof of the trust pass alone
else
  run_pass recorded '{"voice": "Test Voice"}'
  ask_pass
  run_pass real-speech '{"voice": "Test Voice"}' --real-speech
  # No voice set: the default config, which starts on the system voice's tier.
  run_pass real-default '{}' --real-speech
  restart_pass
  trust_pass
fi
[ $FAIL = 0 ] && echo "shadow: PASS" || { echo "shadow: FAIL"; exit 1; }
