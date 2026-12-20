import Foundation
import SonariCore

/// The dead-man hook: `sonari ping` decides with the core's table
/// and acts through these sinks. It never fails, never prints to stdout.
struct PingSinks {
    /// Through the app's queue (one voice); true when the app took the line (2xx).
    var viaApp: (String) -> Bool
    /// Failure earcon and `say`, detached.
    var detached: (String) -> Void
    /// A shadow run prints instead of sounding.
    var printLine: (String) -> Void
}

/// What `sonari ping` heard: an app alive at `port` (a shadow app when
/// `shadow`), or none.
enum PingProbe: Equatable {
    case up(port: Int, shadow: Bool)
    case down
    /// A sandbox refused the loopback connect: nothing is known.
    case sandboxed
}

enum PingRunner {
    /// The decision and its action. The token file is read only when the app
    /// is up, the stamp only when the line would sound. The alarm stamps before
    /// it sounds; a line through the app stamps once the app took it.
    static func run(paths: Paths, envToken: String?, health: Health, shadow: Bool, sinks: PingSinks) {
        let file = health == .up ? Files.readToken(paths) : nil
        func decide(_ stampAge: Double?) -> PingAction {
            pingAction(health: health, envToken: envToken, fileToken: file, stampAge: stampAge, shadow: shadow)
        }
        var action = decide(nil)
        switch action {
        case let .speakViaApp(line), let .sayDetached(line): action = decide(Files.readStamp(paths.deadmanStamp(line))?.age)
        case .silent, .printOnly: break
        }
        switch action {
        case .silent: break
        case let .printOnly(line): sinks.printLine(line)
        case let .speakViaApp(line):
            // Stamped once the app took it; a line it did not take is the alarm's.
            let taken = sinks.viaApp(line)
            Files.stamp(paths.deadmanStamp(line))
            if !taken { sinks.detached(line) }
        case let .sayDetached(line): Files.stamp(paths.deadmanStamp(line)); sinks.detached(line)
        }
    }

    /// `GET /health` within 300 ms per port. The real app is up once it takes
    /// the connection, answered or not: only a refused or unreachable connect
    /// is down (the hang watchdog covers a wedged app). The run is a shadow run
    /// only when the shadow app replies: a stale marker, or its port reused by
    /// another process, must not mute the dead-man, so then the real port is
    /// asked and its answer acted on.
    static func probe(_ paths: Paths, realPort: Int = Identity.port,
                      ask: ((Int) -> Result<Client.Response, Client.Failure>)? = nil) -> PingProbe {
        let ask = ask ?? { Client.call(paths, $0, "GET", "/health", nil, timeout: 0.3, needsToken: false) }
        if let port = Client.shadowPort(paths), case .success = ask(port) { return .up(port: port, shadow: true) }
        switch ask(realPort) {
        case .failure(.down): return .down
        case .failure(.sandboxed): return .sandboxed
        default: return .up(port: realPort, shadow: false)
        }
    }

    /// What the dead-man hook waits for the app's queue.
    static let sayTimeout = 0.5

    /// The real sinks; `port` is the one the probe found the app on. Config
    /// is read only when the app is down and the alarm sounds.
    static func sinks(paths: Paths, port: Int?) -> PingSinks {
        PingSinks(
            viaApp: { line in
                guard let port, case let .success(r) = Client.call(paths, port, "POST", "/say", ["text": line], timeout: sayTimeout)
                else { return false }
                return (200..<300).contains(r.status)
            },
            detached: { Detached.alarm($0, config: Files.loadConfig(paths)) },
            printLine: { try? FileHandle.standardError.write(contentsOf: Data(("sonari ping: " + $0 + "\n").utf8)) })
    }

    /// The real command: always returns, so the process exits 0. `probe` and
    /// `sinks` (given the port that answered) replace the real ones in tests.
    /// Only a connect the sandbox refused is silent (nothing said or stamped).
    /// No environment guard: Claude Code sets `CLAUDE_CODE_CHILD_SESSION=1` in
    /// every hook command, and may set `SANDBOX_RUNTIME` there too, so either
    /// guard could mute the dead-man in every session.
    static func execute(_ paths: Paths, env: [String: String], probe: (Paths) -> PingProbe = { probe($0) },
                        sinks: ((Int?) -> PingSinks)? = nil) {
        let sinks = sinks ?? { Self.sinks(paths: paths, port: $0) }
        let token = env["SONARI_TOKEN"]
        switch probe(paths) {
        case .sandboxed: return
        case .down: run(paths: paths, envToken: token, health: .down, shadow: false, sinks: sinks(nil))
        case let .up(port, shadow): run(paths: paths, envToken: token, health: .up, shadow: shadow, sinks: sinks(port))
        }
    }
}
