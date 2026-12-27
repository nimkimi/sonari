import AppKit
import SonariCore

struct DaemonOptions {
    var shadow = false
    var realSpeech = false
    var port: Int?
    var capture: String?
}

/// The serial executor: every input is reduced on the main queue,
/// the HTTP reply goes out, then the effects run.
@MainActor
final class App {
    let paths: Paths
    let options: DaemonOptions
    private(set) var state: State {
        didSet {
            let now = state.sessions.values.contains { $0.number != nil }
            if now != live { live = now; watchdog.arm(now) }
        }
    }
    /// Any numbered session; the watchdog hears only its changes.
    private var live = false
    private(set) var config: Config
    private(set) var engines: [Tier: Engine] = [:]
    private var listener: Listener?
    private var voices: [VoiceEntry] = []
    private(set) var hotkeys: Hotkeys?
    let keepAlive: KeepAlive
    let watchdog: HangWatchdog
    /// This run wrote the run marker, so only it may clear it.
    private var owned = false
    /// A shadow run's own marker and note, never a real app's.
    private var r1: CrashFiles { paths.crashFiles(shadow: options.shadow) }

    init(paths: Paths, options: DaemonOptions) {
        self.paths = paths
        self.options = options
        config = Files.loadConfig(paths)
        state = State(mode: config.mode, rate: config.rate)
        keepAlive = KeepAlive(recording: options.shadow)
        watchdog = HangWatchdog(onHang: Self.onHang(shadow: options.shadow, config: config))
        let volume: Float = options.realSpeech ? 0 : 1
        let all: [Tier: Engine] = options.shadow && !options.realSpeech
            ? [.ns: RecorderEngine(), .av: RecorderEngine(), .say: RecorderEngine()]
            : [.ns: NSEngine(volume: volume),
               .av: AVEngine(volume: volume),
               .say: SayEngine(silentTo: options.realSpeech ? NSTemporaryDirectory() + "sonari-say-\(getpid()).aiff" : nil)]
        for (tier, engine) in all {
            engine.onSignal = { [unowned self] id, signal in
                Recorder.emit(["sink": "signal", "id": id, "tier": tier.rawValue, "signal": "\(signal)"])
                send(.speech(signal, utterance: id))
            }
        }
        engines = all
    }

    /// A hang: the failure earcon (a shadow run stays silent), then
    /// abort, so launchd restarts the app. `earcon` and `abort` are injectable.
    static func onHang(shadow: Bool, config: Config,
                       earcon: @escaping @Sendable (Config) -> Void = { Detached.failureOnly(config: $0) },
                       abort: @escaping @Sendable () -> Void = { Darwin.abort() }) -> @Sendable () -> Void {
        {
            Log.write("watchdog-hung")
            Recorder.emit(["sink": "watchdog", "hung": true])
            if !shadow { earcon(config) }
            abort()
        }
    }

    func run() throws {
        Log.open(paths.log)
        if options.shadow {
            Recorder.enabled = true
            atexit_b { [marker = paths.shadowMarker] in unlink(marker) }
        }
        handleSignals()
        watchdog.start()
        let token = try Files.ensureToken(paths)
        // The door is this HOME's, so a run under a sacrificial HOME changes nothing.
        let door = SystemLaunchctl.forAccount(home: paths.home)
        for args in Install.startPlan(token: String(decoding: token, as: UTF8.self), shadow: options.shadow) {
            Log.write("launchctl \(args[0]) \(door.run(args))")
        }
        voices = VoiceCatalog.all()
        let port = options.port ?? (options.shadow ? 0 : Identity.port)
        let listener = try Listener(port: port, token: token) { [unowned self] head, route, body in
            respond(head, route, body)
        }
        self.listener = listener
        listener.start { result in onMain { self.listening(result) } }
    }

    /// A clean exit: the exit note and no run marker. The shadow marker
    /// redirects the CLI, so it goes too (atexit).
    private var signalSources: [DispatchSourceSignal] = []
    private func handleSignals() {
        for sig in [SIGTERM, SIGINT, SIGHUP] {
            signal(sig, SIG_IGN)
            let src = DispatchSource.makeSignalSource(signal: sig, queue: .main)
            src.setEventHandler { [unowned self] in
                MainActor.assumeIsolated {
                    recordCleanExit()
                    exit(0)
                }
            }
            src.resume()
            signalSources.append(src)
        }
    }

    /// Counts only, never spoken text.
    func recordCleanExit() {
        guard owned else { return }
        try? Files.write(ExitNote(state: state).encode(), to: r1.exitNote)
        unlink(r1.runMarker)
    }

    private func listening(_ result: Result<Int, Error>) {
        switch result {
        case let .success(port):
            Log.write("listening \(port)\(options.shadow ? " shadow" : "")")
            if options.shadow {
                try? Files.write(Data("\(port)".utf8), to: paths.shadowMarker)
                Recorder.emit(["sink": "ready", "port": port])
            }
            boot()
        case let .failure(error):
            Log.write("bind-failed \(error)")
            let line = "Sonari can't start: port \(options.port ?? Identity.port) in use"
            if options.shadow {
                Recorder.emit(["sink": "bind-failed", "error": "\(error)"])
            } else if (Files.readStamp(paths.bindFailStamp)?.age ?? .infinity) > 600 {
                Files.stamp(paths.bindFailStamp)
                // Outside the queue: the app is about to exit.
                let p = Say.process(voice: config.voice, text: line)
                try? p.run()
                p.waitUntilExit()
            }
            exit(1)
        }
    }

    /// The startup line is the self-test; in a crash loop it speaks at most
    /// once a minute and the last settled tier is reused.
    func boot() {
        let plan = VoiceResolver.plan(for: config.voice, voices: voices, hiddenSystemVoice: VoiceCatalog.hiddenSystemVoice())
        let last = options.shadow ? nil : Files.readStamp(paths.startupStamp)
        let recent = (last?.age ?? .infinity) < 60
        // A note is a clean exit; a marker with no note is a crash. Only after the bind
        // succeeded, so a second app that fails to bind leaves both for the first.
        let note = Files.read(r1.exitNote).flatMap(ExitNote.decode)
        unlink(r1.exitNote)
        let crashed = FileManager.default.fileExists(atPath: r1.runMarker)
        try? Files.write(Data("\(getpid())".utf8), to: r1.runMarker)
        owned = true
        send(.boot(plan: plan, startTier: recent ? last.flatMap { Tier(rawValue: $0.value) } : nil, speak: !recent))
        if let line = restartLine(note: note, previousRun: crashed, startedRecently: recent) { send(.notice(line)) }
        registerHotkeys()
    }

    /// A chord the system refuses is spoken after the startup line. A shadow run
    /// registers only the chords its config names, never the ⌃⌘ defaults.
    private func registerHotkeys() {
        guard !options.shadow || !config.keys.isEmpty else { return }  // no chord to take: no handler, no claim on `Hotkeys.current`
        let keys = Hotkeys { [unowned self] verb in send(.control(verb)) }
        hotkeys = keys
        for line in keys.register(keys: config.keys, only: options.shadow) { send(.notice(line)) }
    }

    func send(_ input: Input) { run(apply(input)) }

    /// The one place input meets the reducer.
    private func apply(_ input: Input) -> [Effect] {
        let (s, fx) = reduce(state, input, at: Date().timeIntervalSince1970)
        state = s
        return fx
    }

    private func applyClaude(_ head: HTTP.Head, _ body: [UInt8]) -> ([Effect], [UInt8]) {
        let (s, fx, reply) = handleClaude(state, body, child: head.value("x-sonari-child") == "1",
                                          at: Date().timeIntervalSince1970)
        state = s
        return (fx, reply)
    }

    /// Effects, run in input order. A cold keep-alive pauses the queue for its
    /// warm-up: the rest of its batch and every later batch wait.
    private var queue: [Effect] = []
    private var draining = false
    private var paused = false

    private func run(_ effects: [Effect]) {
        queue += effects
        // An effect that sends an input (an engine callback) only queues its effects.
        guard !draining, !paused else { return }
        draining = true
        defer { draining = false }
        while !paused, !queue.isEmpty {
            // A cold output needs a moment: what follows waits for it.
            guard perform(queue.removeFirst()) else { continue }
            paused = true
            keepAlive.afterWarm { [unowned self] in
                paused = false
                run([])
            }
        }
    }

    /// True when it woke a cold output.
    private func perform(_ e: Effect) -> Bool {
        switch e {
        case let .speak(id, text, tier):
            // Held back, then cut by a later input: it must not play.
            guard state.inFlight?.id == id else {
                Log.write("speak-dropped")
                return false
            }
            Recorder.emit(["sink": "synth", "id": id, "tier": tier.rawValue, "text": text,
                           "voice": state.plan.identifiers[tier] ?? "default", "wpm": config.rate])
            engines[tier]!.speak(id: id, text: text, voice: state.plan.identifiers[tier], wpm: config.rate)
        case let .stop(tier):
            engines[tier]!.stop()
        case let .earcon(e):
            Earcons.play(e, config: config)
        case let .after(seconds, timer):
            DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { [unowned self] in
                onMain { self.send(.timer(timer)) }
            }
        case let .settled(tier):
            Files.stamp(paths.startupStamp, tier.rawValue)
            Log.write("engine \(tier.rawValue)")
            Recorder.emit(["sink": "settled", "tier": tier.rawValue,
                           "voice": state.plan.identifiers[tier] ?? "default"])
        case let .log(line):
            Log.write(line)
        case let .setRate(wpm):
            config.rate = wpm  // engines read it at the next utterance
            try? Files.saveConfig(config, paths)
        case let .setMode(mode):
            config.mode = mode
            try? Files.saveConfig(config, paths)
        case let .keepAlive(on):
            keepAlive.set(on)
            return on && keepAlive.warming
        }
        return false
    }

    /// Reduce first, reply, then effects: the reply returns with the effects
    /// deferred to `after` so it leaves before any engine work.
    func respond(_ head: HTTP.Head, _ route: HTTP.Route?, _ body: [UInt8]?) -> (reply: [UInt8], after: () -> Void) {
        var deferred: [Effect] = []
        func reduceNow(_ input: Input) { deferred += apply(input) }
        let reply: [UInt8]
        switch route {
        case .health:
            reply = HTTP.response(200, json(["ok": true, "version": Identity.version]))
        case .say:
            if let text = field(body, "text") as? String, !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                Log.write("say")
                reduceNow(.agent(.direct(text)))
                reply = HTTP.response(200)
            } else {
                reply = HTTP.response(400, json(["error": "say needs text"]))
            }
        case .claude:
            record(head, body)
            let (fx, out) = body.map { applyClaude(head, $0) } ?? ([], [])
            deferred += fx
            reply = HTTP.response(200, out)
        case .ctl("status"):
            let report = StatusReport(state: state, version: Identity.version, now: Date().timeIntervalSince1970,
                                      unregistered: hotkeys?.unregistered ?? [])
            reply = HTTP.response(200, (try? JSONEncoder().encode(report)).map(Array.init) ?? [])
        case .ctl("voice"):
            reply = setVoice(field(body, "name") as? String, reduceNow)
        case let .ctl(name):
            reply = control(name, body, reduceNow)
        case nil:
            reply = HTTP.response(404)
        }
        return (reply, { [unowned self] in run(deferred) })
    }

    /// `/ctl/<verb>`: the verb runs and its reply sentence comes back. A rate or
    /// mode with no usable value is the caller's mistake (400).
    private func control(_ name: String, _ body: [UInt8]?, _ reduceNow: (Input) -> Void) -> [UInt8] {
        // The value as text: a number or a string.
        let value = field(body, "value")
        guard let verb = Control.verb(name, value: (value as? String) ?? (value as? Int).map(String.init)) else {
            return Control.needs[name].map { HTTP.response(400, json(["error": $0])) } ?? HTTP.response(404)
        }
        reduceNow(.control(verb))
        return HTTP.response(200, json(["said": state.lastReply ?? ""]))
    }

    private func setVoice(_ name: String?, _ reduceNow: (Input) -> Void) -> [UInt8] {
        guard let name else { return HTTP.response(400, json(["error": "voice needs a name"])) }
        let plan = VoiceResolver.plan(for: name, voices: voices)
        if plan.fellBack { return HTTP.response(404, json(["error": "No voice named \(name)."])) }
        config.voice = name
        try? Files.saveConfig(config, paths)
        Log.write("voice-set")
        // The self-test line is the audition, in the new voice.
        reduceNow(.boot(plan: plan, startTier: nil, speak: true))
        return HTTP.response(200, json(["voice": name, "tiers": plan.tiers.map(\.rawValue)]))
    }

    /// Shadow only: which headers Claude sends, never the body; bodies
    /// are captured only with `--capture`.
    private func record(_ head: HTTP.Head, _ body: [UInt8]?) {
        guard options.shadow else { return }
        let seen = ["host", "origin", "content-type", "transfer-encoding", "content-length", "x-sonari-child"]
            .map { "\($0)=\(head.value($0) ?? "-")" }
        Log.write("claude headers [\(head.headers.map(\.name).joined(separator: ","))] \(seen.joined(separator: " "))")
        Recorder.emit(["sink": "claude", "headers": head.headers.map(\.name), "body": body?.count ?? -1])
        guard options.shadow, let dir = options.capture, let body else { return }
        let n = (try? FileManager.default.contentsOfDirectory(atPath: dir).count) ?? 0
        try? Files.write(Data(body), to: "\(dir)/\(String(format: "%04d", n)).json")
    }

    private func field(_ body: [UInt8]?, _ key: String) -> Any? {
        guard let body, let obj = try? JSONSerialization.jsonObject(with: Data(body)) as? [String: Any] else { return nil }
        return obj[key]
    }

    private func json(_ obj: [String: Any]) -> [UInt8] {
        Array((try? JSONSerialization.data(withJSONObject: obj, options: [.sortedKeys])) ?? Data())
    }

}
