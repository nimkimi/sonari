import Foundation

// Trust: the dead-man ping, the restart note, the hang watchdog.

public enum Health: Sendable { case up, down }

/// What `sonari ping` does. It always exits 0 with empty stdout; the shell
/// stamps the line's own stamp (`Ping.stampFile`) whenever it sounds.
public enum PingAction: Sendable, Equatable {
    case silent
    /// The app is up: the line goes through its queue (one voice).
    case speakViaApp(String)
    /// The app is down: failure earcon, then `say` spawned detached.
    case sayDetached(String)
    /// A shadow run: printed (to stderr), never sounded.
    case printOnly(String)
}

public enum Ping {
    /// The dead-man sounds at most once per this many seconds.
    public static let every = 600.0

    static let down = "Sonari is down"
    static let missing = "Sonari token missing"
    static let stale = "Sonari token is stale. Restart Claude."

    /// Each line has its own stamp, so one never mutes another (down above all).
    static func stampFile(_ line: String) -> String {
        switch line {
        case missing: "deadman.missing.stamp"
        case stale: "deadman.stale.stamp"
        default: "deadman.stamp"
        }
    }
}

/// Down beats a token problem; an empty `$SONARI_TOKEN` beats a stale one. A
/// stale token is judged only against a token file that could be read.
public func pingAction(health: Health, envToken: String?, fileToken: String?, stampAge: Double?, shadow: Bool) -> PingAction {
    let env = (envToken ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    let file = (fileToken ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    let line: String
    switch health {
    case .down: line = Ping.down
    case .up where env.isEmpty: line = Ping.missing
    case .up where !file.isEmpty && env != file: line = Ping.stale
    case .up: return .silent
    }
    if shadow { return .printOnly(line) }
    if let stampAge, stampAge < Ping.every { return .silent }
    return health == .up ? .speakViaApp(line) : .sayDetached(line)
}

/// Written on SIGTERM, counts only: never spoken text.
public struct ExitNote: Codable, Sendable, Equatable {
    public let unread: Int
    public let sessions: Int

    public init(unread: Int, sessions: Int) {
        self.unread = unread
        self.sessions = sessions
    }

    /// Queued sentences, counted as the unmute line counts them; the line
    /// calls them replies.
    public init(state: State) {
        let counts = unreadCounts(state)
        self.init(unread: counts.reduce(0, +), sessions: counts.count)
    }

    public func encode() -> Data {
        let e = JSONEncoder()
        e.outputFormatting = .sortedKeys
        // Safe: two integers.
        return try! e.encode(self)
    }

    /// Nil for anything but two counts of zero or more.
    public static func decode(_ data: Data) -> ExitNote? {
        guard let n = try? JSONDecoder().decode(ExitNote.self, from: data), n.unread >= 0, n.sessions >= 0 else { return nil }
        return n
    }
}

/// Unread sentences per session that has any, in session order.
func unreadCounts(_ s: State) -> [Int] {
    s.order.map { s.sessions[$0]!.queuedText }.filter { $0 > 0 }
}

/// The line queued after the startup line. `previousRun`: the run marker was
/// found, so the last run never reached its exit. A note wins: it is written
/// only on a clean exit. `startedRecently`: the startup line spoke under a
/// minute ago, so a crash loop stays as quiet as that line. Nil on a first start.
public func restartLine(note: ExitNote?, previousRun: Bool, startedRecently: Bool = false) -> String? {
    let pending = "questions unknown until each session's next event."
    if let note, note.unread == 0 { return "Sonari restarted. Pending " + pending }
    if let note {
        return "Sonari restarted. Dropped \(note.unread) unread repl\(note.unread == 1 ? "y" : "ies") in "
            + "\(note.sessions) session\(note.sessions == 1 ? "" : "s"); pending " + pending
    }
    return previousRun && !startedRecently ? "Sonari restarted after a crash; anything unread is gone." : nil
}

/// launchd restarts crashes, not hangs. The shell ticks this every
/// `interval` from its own queue and beats it from the executor; armed while
/// sessions are live.
public struct Watchdog: Sendable, Equatable {
    public enum Verdict: Sendable { case ok, hung }

    public static let interval = 5.0
    /// Seconds without a beat that count as a hang.
    public static let limit = 10.0

    public var lastBeat = 0.0
    public var armed = false
    var lastTick = 0.0

    public init() {}

    /// Arming starts the clock afresh: a beat from before is not a hang.
    public mutating func arm(_ live: Bool, at: Double) {
        if live && !armed { (lastBeat, lastTick) = (at, at) }
        armed = live
    }

    public mutating func beat(at: Double) { lastBeat = at }

    /// A gap between ticks longer than the limit means the Mac slept (or the
    /// timer was starved), not that the executor hung: the clock restarts.
    public mutating func tick(_ now: Double) -> Verdict {
        defer { lastTick = now }
        guard armed else { return .ok }
        if now - lastTick > Watchdog.limit { lastBeat = now }
        return now - lastBeat >= Watchdog.limit ? .hung : .ok
    }
}
