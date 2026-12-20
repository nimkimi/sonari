import AppKit
import SonariCore

let usage = """
usage: sonari <command>
  daemon [--shadow] [--real-speech] [--port N] [--capture DIR]
  say "text"        speak through the queue
  status            sessions, engine, voice
  hush              stop what is playing and drop the rest of this turn
  stop              mute or unmute; text keeps queuing while muted
  back              read the last reply again from the sentence before
  skip              skip the sentence playing
  replay            read the last reply again from its start
  jump              next session with something waiting
  decision          read the oldest waiting question
  where             what each session is doing
  faster | slower   speech rate, 25 wpm a step
  rate N            speech rate in words per minute
  mode [full|finals|alerts]
                    what is read; no value cycles
  voice [name]      list voices, or set and hear one
  install           copy the binary, make token and config, write the LaunchAgent and the CLI link
  uninstall         remove the link, LaunchAgent and binary; config and token stay
  hooks             print the hook block, the shell export line and the sandbox entry
  doctor            check the app, hooks, last hooks, last utterance, chords, Sonari 0.x and the app token
  ping              dead-man check for the hooks; always exits 0 and prints nothing to stdout
  version
"""

func fail(_ line: String) -> Never {
    try? FileHandle.standardError.write(contentsOf: Data((line + "\n").utf8))
    exit(1)
}

/// One call, or exit 1 with the CLI's one-line reason.
func callOrFail(_ paths: Paths, _ path: String, _ body: [String: Any]) -> Client.Response {
    switch Client.call(paths, "POST", path, body) {
    case let .failure(f): fail(Client.message(f))
    case let .success(r) where r.status != 200: fail("sonari: " + (Client.error(r.body) ?? "status \(r.status)"))
    case let .success(r): return r
    }
}

func parseDaemon(_ args: [String]) -> DaemonOptions {
    var o = DaemonOptions()
    var it = args.makeIterator()
    while let a = it.next() {
        switch a {
        case "--shadow": o.shadow = true
        case "--real-speech": o.realSpeech = true
        case "--port": o.port = it.next().flatMap(Int.init) ?? { fail("sonari: --port needs a number") }()
        case "--capture": o.capture = it.next() ?? { fail("sonari: --capture needs a directory") }()
        default: fail(usage)
        }
    }
    // Capture writes conversation text, and real-speech is a test pass: shadow only.
    if (o.capture != nil || o.realSpeech) && !o.shadow { fail("sonari: --capture and --real-speech need --shadow") }
    return o
}

@MainActor
func main() {
    // A closed pipe or a reset socket fails that write; it never ends the process.
    signal(SIGPIPE, SIG_IGN)
    let paths = Paths(home: Files.home)
    let args = Array(CommandLine.arguments.dropFirst())
    guard let command = args.first else { fail(usage) }
    let rest = Array(args.dropFirst())

    switch command {
    case "daemon":
        let app = App(paths: paths, options: parseDaemon(rest))
        do { try app.run() } catch { fail("sonari: cannot start: \(error)") }
        // NSApplication's loop, not a bare run loop: only it dispatches Carbon hot-key events.
        withExtendedLifetime(app) { NSApplication.shared.setActivationPolicy(.prohibited); NSApplication.shared.run() }

    case "say":
        let text = rest.joined(separator: " ")
        guard !text.isEmpty else { fail("usage: sonari say \"text\"") }
        _ = callOrFail(paths, "/say", ["text": text])

    case "status":
        let r = callOrFail(paths, "/ctl/status", [:])
        guard let report = try? JSONDecoder().decode(StatusReport.self, from: r.body) else { fail("sonari: bad status reply") }
        print(report.text)

    case _ where Control.verb(command, value: rest.first) != nil || Control.needs[command] != nil:
        // The registry's verbs, plus rate and mode with their value; the app judges the value.
        let r = callOrFail(paths, "/ctl/\(command)", rest.first.map { ["value": $0] } ?? [:])
        guard let said = (try? JSONSerialization.jsonObject(with: r.body) as? [String: Any])?["said"] as? String else {
            fail("sonari: bad reply")
        }
        print(said)

    case "voice":
        if rest.isEmpty {
            var tiers: [String: Set<Tier>] = [:]
            for v in VoiceCatalog.all() { tiers[v.name, default: []].insert(v.tier) }
            print("Voices (set with: sonari voice <name>):")
            for name in tiers.keys.sorted(by: { $0.localizedStandardCompare($1) == .orderedAscending }) {
                print("  \(name)  [\(Tier.allCases.filter(tiers[name]!.contains).map(\.rawValue).joined(separator: ", "))]")
            }
            return
        }
        let name = rest.joined(separator: " ")
        _ = callOrFail(paths, "/ctl/voice", ["name": name])
        print("Voice set: \(name). Listen for the line in it.")

    case "install", "uninstall":
        // launchctl runs only when HOME is the account's own home: a sacrificial HOME gets files.
        let launchctl = SystemLaunchctl.forAccount(home: Files.home)
        let real = launchctl.realHome
        do {
            let lines = command == "install"
                ? try Installer.install(paths: paths, binary: Bundle.main.executablePath ?? CommandLine.arguments[0],
                                        realHome: real, uid: Int(getuid()), launchctl: launchctl)
                : try Installer.uninstall(paths: paths, realHome: real, uid: Int(getuid()), launchctl: launchctl)
            print(lines.joined(separator: "\n"))
        } catch {
            fail("sonari: \(command) failed: \(error)")
        }

    case "hooks":
        print(Hooks.text)

    case "doctor":
        let reply = Client.call(paths, "POST", "/ctl/status", [:])
        var status: StatusReport?
        var failure: Client.Failure?
        switch reply {
        case let .success(r): status = try? JSONDecoder().decode(StatusReport.self, from: r.body)
        case let .failure(f): failure = f
        }
        let door = SystemLaunchctl.forAccount(home: Files.home)
        let facts = DoctorRun.facts(paths: paths, status: status,
                                    sandboxed: DoctorRun.sandboxed(env: ProcessInfo.processInfo.environment, failure: failure),
                                    realHome: door.realHome, launchctl: door, uid: Int(getuid()))
        print(DoctorRun.report(facts))
        // One spoken verdict, through the app when it is up.
        if status != nil { _ = Client.call(paths, "POST", "/say", ["text": Doctor.verdict(facts)]) }
        if Doctor.rows(facts).contains(where: { $0.status == .fail }) { exit(1) }

    case "ping":
        PingRunner.execute(paths, env: ProcessInfo.processInfo.environment)
        exit(0)

    case "version":
        print(Identity.version)

    default:
        fail(usage)
    }
}

MainActor.assumeIsolated { main() }
