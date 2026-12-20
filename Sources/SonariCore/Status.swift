import Foundation

/// What `sonari status` shows. Built from State plus what only the
/// shell knows (resolved identifier, version).
public struct StatusReport: Codable, Sendable, Equatable {
    public struct Session: Codable, Sendable, Equatable {
        /// nil for the direct session.
        public let number: Int?
        public let label: String
        public let fidelity: String
        public let queued: Int
        public let spoken: Int
        public let dropped: Int
        /// Pending decisions by type, in arrival order.
        public let asks: [String]
        /// Its last Stop left background work.
        public let background: Bool
    }

    public let version: String
    public let tier: String
    public let voice: String
    public let voiceIdentifier: String?
    public let mode: String
    public let speaking: Bool
    public let hushed: Bool
    public let muted: Bool
    public let rate: Int
    public let sessions: [Session]
    // Later fields are optional, so a reply from an older app still decodes
    // (doctor then reports the version mismatch).
    /// Wall-clock time of the last request per known hook event.
    public let lastHook: [String: Double]?
    public let lastUtterance: Bool?
    /// Chords the system refused at startup (only the shell knows).
    public let unregistered: [String]?
    /// When the app first booted.
    public let startedAt: Double?
    /// The report's own time, so ages need no clock.
    public let now: Double?

    /// `now` defaults to the last input's time; the shell passes the clock.
    public init(state: State, version: String, now: Double? = nil, unregistered: [String] = []) {
        self.version = version
        lastHook = state.lastHook
        lastUtterance = state.lastUtterance
        self.unregistered = unregistered
        startedAt = state.startedAt
        self.now = now ?? state.now
        tier = state.tier.rawValue
        voice = state.plan.spokenVoice
        voiceIdentifier = state.plan.identifiers[state.tier]
        mode = state.mode.rawValue
        speaking = state.inFlight != nil
        hushed = state.hushed
        muted = state.muted
        rate = state.rate
        sessions = state.order.map { id in
            let q = state.sessions[id]!
            return Session(number: q.number, label: q.label, fidelity: q.fidelity.rawValue, queued: q.pending.count,
                           spoken: q.spoken, dropped: q.dropped, asks: q.asks.map(\.ask.type.rawValue),
                           background: q.background)
        }
    }

    public var text: String {
        var lines = ["Sonari \(version) · \(tier) engine · \(voice)" + (voiceIdentifier.map { " (\($0))" } ?? ""),
                     "Mode \(mode), \(rate) wpm. " + (speaking ? "Speaking." : "Idle.") + (hushed ? " Hushed." : "")
                         + (muted ? " Muted." : "")]
        if sessions.isEmpty { lines.append("No sessions.") }
        for s in sessions {
            lines.append((s.number.map { "Session \($0), " } ?? "") + "\(s.label) (\(s.fidelity)): \(s.queued) queued, \(s.spoken) spoken"
                + (s.dropped > 0 ? ", \(s.dropped) dropped" : "") + s.asks.map { ", \($0) waiting" }.joined()
                + (s.background ? ", paused on background work" : ""))
        }
        if !hookAges.isEmpty { lines.append("Hooks: " + hookAges.joined(separator: ", ") + ".") }
        return lines.joined(separator: "\n")
    }

    /// "Stop 5 s ago" for each event heard from, in documented order.
    public var hookAges: [String] {
        Hooks.events.compactMap { e in lastHook?[e.name].map { "\(e.name) \(Self.age((now ?? $0) - $0))" } }
    }

    static func age(_ seconds: Double) -> String {
        switch seconds {
        case ..<1: "just now"
        case ..<60: "\(Int(seconds)) s ago"
        case ..<3600: "\(Int(seconds / 60)) min ago"
        default: "\(Int(seconds / 3600)) h ago"
        }
    }
}
