/// Controls: one registry generates the chords, CLI verbs and
/// `/ctl` routes; every verb answers with a sentence.

public enum Verb: Sendable, Equatable {
    case hush, stop, back, skip, replay, jump, decision, `where`, rateUp, rateDown
    case rate(Int)
    /// nil: the next mode.
    case mode(Mode?)
}

/// A key chord as written in config `keys`, e.g. "ctrl+opt+shift+f1".
public struct Chord: Sendable, Equatable {
    public enum Modifier: String, Sendable, CaseIterable, Comparable {
        case ctrl, opt, shift, cmd
        public static func < (a: Modifier, b: Modifier) -> Bool { allCases.firstIndex(of: a)! < allCases.firstIndex(of: b)! }
        var spoken: String { ["control", "option", "shift", "command"][Self.allCases.firstIndex(of: self)!] }
    }

    public let modifiers: Set<Modifier>
    /// A letter, a digit, "=", "-", f1...f20, or the arrows left, right and up.
    public let key: String

    public init(modifiers: Set<Modifier>, key: String) { (self.modifiers, self.key) = (modifiers, key) }

    static let aliases: [String: Modifier] = ["ctrl": .ctrl, "control": .ctrl, "opt": .opt, "option": .opt, "alt": .opt,
                                              "shift": .shift, "cmd": .cmd, "command": .cmd]
    public static let keys: Set<String> = Set("abcdefghijklmnopqrstuvwxyz0123456789=-".map(String.init)).union((1...20).map { "f\($0)" })
        .union(["left", "right", "up"])

    /// At least one modifier and exactly one known key; nil otherwise.
    public static func parse(_ text: String) -> Chord? {
        var mods: Set<Modifier> = []
        var key: String?
        let parts = text.lowercased().split(separator: "+", omittingEmptySubsequences: false).map(String.init)
        for part in parts {
            if let m = aliases[part] { mods.insert(m) } else if key == nil, keys.contains(part) { key = part } else { return nil }
        }
        guard let key, !mods.isEmpty else { return nil }
        return Chord(modifiers: mods, key: key)
    }

    /// "control command S", for "Shortcut control command S is taken."
    public var spoken: String {
        let name = ["=": "equals", "-": "minus", "left": "left arrow", "right": "right arrow", "up": "up arrow"][key] ?? key.uppercased()
        return (modifiers.sorted().map(\.spoken) + [name]).joined(separator: " ")
    }
}

public struct Control: Sendable, Equatable {
    /// The config `keys` name, `/ctl` route and CLI word.
    public let name: String
    public let verb: Verb
    /// The default chord.
    public let chord: String

    public static let all: [Control] = [
        Control(name: "hush", verb: .hush, chord: "ctrl+cmd+s"),
        Control(name: "stop", verb: .stop, chord: "ctrl+cmd+m"),
        Control(name: "back", verb: .back, chord: "ctrl+cmd+left"),
        Control(name: "skip", verb: .skip, chord: "ctrl+cmd+right"),
        Control(name: "replay", verb: .replay, chord: "ctrl+cmd+up"),
        Control(name: "jump", verb: .jump, chord: "ctrl+cmd+j"),
        Control(name: "decision", verb: .decision, chord: "ctrl+cmd+d"),
        Control(name: "where", verb: .where, chord: "ctrl+cmd+w"),
        Control(name: "faster", verb: .rateUp, chord: "ctrl+cmd+="),
        Control(name: "slower", verb: .rateDown, chord: "ctrl+cmd+-"),
        Control(name: "mode", verb: .mode(nil), chord: "ctrl+cmd+v"),
    ]

    /// Each control's chord; a config `keys` entry overrides it by name, and an
    /// invalid or empty one binds nothing (never the ⌃⌘ default Sonari 0.x holds).
    public static func chords(_ keys: [String: String]) -> [(control: Control, chord: Chord?)] {
        all.map { c in (c, Chord.parse(keys[c.name] ?? c.chord)) }
    }

    /// The verbs that take a value, with the sentence when the value is unusable.
    public static let needs = ["rate": "rate needs a number", "mode": "mode needs full, finals or alerts"]

    /// A CLI word or `/ctl` route with its value: `rate 250`, `mode finals`, `hush`.
    public static func verb(_ word: String, value: String? = nil) -> Verb? {
        switch word {
        case "rate": return value.flatMap(Int.init).map(Verb.rate)
        case "mode":
            guard let value else { return .mode(nil) }
            return Mode(rawValue: value.lowercased()).map { .mode($0) }
        default: return all.first { $0.name == word }?.verb
        }
    }
}

/// A sentence waiting to be spoken, with what it is for.
public struct Line: Sendable, Equatable {
    public let text: String
    public let role: Role

    static func reply(_ text: String) -> Line { Line(text: text, role: .reply) }
}

/// Every verb answers; the answer preempts what is playing.
func control(_ s: inout State, _ fx: inout [Effect], _ verb: Verb) {
    let cut = s.inFlight.flatMap { $0.role == .selfTest ? nil : $0 }
    // What `where` and `hush` describe is the state before the cut.
    let digest = verb == .where ? whereDigest(s) : ""
    preempt(&s, &fx, requeue: verb != .hush)
    // These move the voice or stop it: a rewind ends.
    if [.hush, .stop, .jump, .decision].contains(verb) { s.rewind = nil }
    // nil: the verb's answer is the speech it starts.
    var line: Line?
    var dropped: String?
    switch verb {
    case .hush:
        hush(&s)
        line = .reply(cut != nil ? "Stopped." : "Quiet.")
    case .stop:
        line = .reply(s.muted ? unmuted(&s) : "Muted.")
        s.muted.toggle()
    case .back, .replay:
        if !rewind(&s, from: verb == .replay ? 0 : nil, cut: cut) { line = .reply("Nothing to repeat.") }
    case .skip:
        line = skip(&s, &fx, cut)
    case .jump:
        dropped = endHush(&s)
        line = jump(&s)
    case .decision:
        dropped = endHush(&s)
        line = decisionNow(&s)
    case .where:
        line = .reply(digest)
    case .rateUp:
        line = setRate(&s, &fx, s.rate + 25)
    case .rateDown:
        line = setRate(&s, &fx, s.rate - 25)
    case let .rate(n):
        line = setRate(&s, &fx, n)
    case let .mode(m):
        let all = Mode.allCases
        s.mode = m ?? all[(all.firstIndex(of: s.mode)! + 1) % all.count]
        fx.append(.setMode(s.mode))
        line = .reply(s.mode.rawValue.capitalized + ".")
    }
    // The newest answer wins over one still waiting behind the startup line.
    s.replies = (dropped.map { [.reply($0)] } ?? []) + (line.map { [$0] } ?? [])
    s.lastReply = line == nil ? started(s) ?? cut?.text : s.replies.map(\.text).joined(separator: " ")
}

/// The sentence a verb started instead of a reply: playing now, or next once the startup line ends.
func started(_ s: State) -> String? {
    if let cur = s.inFlight, cur.role != .selfTest { return cur.text }
    return s.rewind.flatMap { r in s.sessions[r.session]?.reply.dropFirst(r.next).first?.text }
}

/// back (`from` nil) or replay (`from` 0) over the speaker's last reply, or
/// the rewound one: back goes to the sentence before the one playing, else
/// before the end. False when there is no such sentence. A live sentence cut
/// as the first of a newer turn belongs to a reply not yet stored: the stored
/// one is the last turn's, so it counts as empty, and replay lets the queue
/// read the new reply from that sentence.
func rewind(_ s: inout State, from: Int?, cut: InFlight?) -> Bool {
    guard let id = s.rewind?.session ?? s.speaker, let reply = s.sessions[id]?.reply else { return false }
    if case .session(id)? = cut?.role, cut?.item?.turn != reply.last?.turn { return from == 0 }
    let target = from ?? (s.rewind?.next ?? reply.count) - 1
    guard reply.indices.contains(target) else { return false }
    s.rewind = Rewind(session: id, next: target)
    return true
}

/// Cut the reply sentence playing, live or read again, or a session's name line, and go on with the
/// next; anything else cut is put back as by any control. Answers only when
/// nothing follows.
func skip(_ s: inout State, _ fx: inout [Effect], _ cut: InFlight?) -> Line? {
    guard let cut else { return .reply("Nothing playing.") }
    switch cut.role {
    case let .session(id):
        // Heard in part: back reaches it; counted in status, never said.
        s.sessions[id]?.pending.removeFirst()
        if let item = cut.item { s.sessions[id]?.hear(item) }
        drop(&s, id, 1)
    case let .announce(id):
        // The name line was the heard part: the first sentence follows, not the name again.
        s.heardFrom = id
    case .again:
        s.rewind?.next += 1
    default:
        break
    }
    pump(&s, &fx)
    return started(s) == nil ? .reply("End.") : nil
}

/// Clamped to the range; "250."
func setRate(_ s: inout State, _ fx: inout [Effect], _ wpm: Int) -> Line {
    s.rate = Config.clampRate(wpm)
    fx.append(.setRate(s.rate))
    return .reply("\(s.rate).")
}

/// A control may cut. The cut sentence goes back to the head of its
/// queue (nothing is lost), except under hush, which drops the turn's text; a
/// cut ask line, receipt or notice is not turn text and is said after hush ends.
/// The startup line is never cut.
func preempt(_ s: inout State, _ fx: inout [Effect], requeue: Bool) {
    guard let cur = s.inFlight, cur.role != .selfTest else { return }
    fx.append(.stop(tier: cur.tier))
    s.inFlight = nil
    switch cur.role {
    case let .ask(id, key):
        unannounce(&s, cur, id, key, requeue: requeue)
    case let .session(id):
        if requeue, let item = cur.item { s.sessions[id]?.pending.insert(item, at: 0) } else { drop(&s, id, 1, cause: .hush) }
    case let .receipt(id):
        if let item = cur.item { s.sessions[id]?.pending.insert(item, at: 0) }
    case .notice:
        s.notices.insert(cur.text, at: 0)
    case .announce:
        s.heardFrom = nil
    case .selfTest, .reply, .again:
        break
    }
}

/// The speaker's text and the rest of its turn are dropped and counted;
/// its asks and receipts stay.
func hush(_ s: inout State) {
    s.hushed = true
    s.hushedSession = s.speaker
    guard let id = s.speaker, s.sessions[id] != nil else { return }
    drop(&s, id, s.sessions[id]!.queuedText, cause: .hush)
    var q = s.sessions[id]!
    q.pending.removeAll { $0.kind == .text }
    q.turn.messages = []
    q.turn.interrupted = true
    q.turn.hushed = true
    s.sessions[id] = q
}

/// The asks that only sounded while hushed are queued now. Returns what
/// hush dropped, "12 dropped.", to be said before what follows.
@discardableResult
func endHush(_ s: inout State) -> String? {
    guard s.hushed else { return nil }
    s.hushed = false
    s.hushedSession = nil
    for id in s.order {
        for p in s.sessions[id]!.asks where p.phase == .idle { queueAnnouncement(&s, id, p.ask.key) }
    }
    defer { s.hushDropped = 0 }
    return s.hushDropped > 0 ? "\(s.hushDropped) dropped." : nil
}

/// "Unmuted, 3 unread in 2 sessions, 40 dropped." The count is said once.
func unmuted(_ s: inout State) -> String {
    let counts = unreadCounts(s)
    let unread = counts.reduce(0, +)
    var parts = ["Unmuted"]
    if unread > 0 { parts.append("\(unread) unread in \(counts.count) session\(counts.count == 1 ? "" : "s")") }
    if s.muteDropped > 0 { parts.append("\(s.muteDropped) dropped") }
    s.muteDropped = 0
    return parts.joined(separator: ", ") + "."
}

/// While muted the oldest queued ask announcement still plays.
func announceMuted(_ s: inout State, _ fx: inout [Effect]) {
    guard let best = oldestAsk(s) else { return }
    takeVoice(&s, best.id)
    sayItem(&s, &fx, best.id, s.sessions[best.id]!.pending.remove(at: best.index))
}

/// The next session after the speaker, in order and wrapping, with text or an
/// unannounced ask; its asks are queued even in Alerts.
func jump(_ s: inout State) -> Line {
    let start = s.speaker.flatMap { s.order.firstIndex(of: $0) }.map { $0 + 1 } ?? 0
    let ring = s.order[start...] + s.order[..<start]
    guard let id = ring.first(where: { id in
        let q = s.sessions[id]!
        return q.queuedText > 0 || q.asks.contains { $0.phase != .announced }
    }) else { return .reply("Nothing waiting.") }
    for p in s.sessions[id]!.asks where p.phase == .idle || p.phase == .held {
        queueAnnouncement(&s, id, p.ask.key, force: true)
    }
    takeVoice(&s, id)
    s.heardFrom = id
    return Line(text: s.sessions[id]!.name + ".", role: .announce(id))
}

/// The oldest unannounced ask, else the newest pending one, announced now:
/// the voice moves there. The ask counts as announced once its line starts.
func decisionNow(_ s: inout State) -> Line {
    let all = s.order.flatMap { id in s.sessions[id]!.asks.map { (id: id, p: $0) } }.sorted { $0.p.seq < $1.p.seq }
    guard let pick = all.first(where: { $0.p.phase != .announced }) ?? all.last else {
        return .reply("No decision waiting.")
    }
    takeVoice(&s, pick.id)
    s.heardFrom = pick.id
    return Line(text: announcement(pick.p.ask, s.sessions[pick.id]!), role: .ask(pick.id, key: pick.p.ask.key))
}

/// `where`: one sentence per session, then the hush and mute states. The
/// `sonari say` session is named only while it speaks or has text queued.
func whereDigest(_ s: State) -> String {
    var lines = s.order.compactMap { id -> String? in
        let q = s.sessions[id]!
        var parts: [String] = []
        if s.inFlight?.role.session == id { parts.append("speaking") }
        let queued = q.queuedText
        if queued > 0 { parts.append("\(queued) queued") }
        if q.number == nil && parts.isEmpty { return nil }
        parts += q.asks.map { $0.ask.type == .notice ? "needs you" : ($0.ask.type == .elicitation ? "input" : $0.ask.type.rawValue) + " waiting" }
        if parts.isEmpty { parts.append(q.background ? "paused on background work" : "idle") }
        return "\(q.name): \(parts.joined(separator: ", "))."
    }
    if lines.isEmpty { lines.append("No sessions.") }
    if s.hushed { lines.append("Hushed.") }
    if s.muted { lines.append("Muted.") }
    return lines.joined(separator: " ")
}
