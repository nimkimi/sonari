/// The pure core: `reduce(State, Input) -> (State, [Effect])`.
/// No I/O, no clock: time arrives as `at`, timers return as inputs.

public enum Earcon: String, Sendable, CaseIterable {
    case needsYou, done, failure
}

public enum SpeechSignal: Sendable, Equatable {
    case started
    /// `words`: word callbacks seen, when the engine reports them.
    case finished(words: Int?)
    case failed
}

public enum TimerID: Sendable, Equatable, Hashable {
    /// The startup line's start-signal deadline (the self-test).
    case startDeadline(utterance: Int)
    /// Any utterance: a hung engine must not hold the voice forever.
    case finishDeadline(utterance: Int)
    /// The speaker's grace has run out.
    case grace(Int)
    /// A session's partial sentence has been idle for the grace.
    case flush(session: String, gen: Int)
    /// A session silent for 2 h with nothing queued is freed.
    case expire(session: String)
    /// An ask's announcement waits up to 300 ms for its message's final batch.
    case askHold(session: String, key: String)
    /// Re-checks whether the keep-alive may stop.
    case keepAlive
}

public enum Input: Sendable, Equatable {
    /// App start: speak the startup line on the plan's tiers, beginning at `startTier`.
    case boot(plan: VoicePlan, startTier: Tier?, speak: Bool)
    case agent(Event)
    /// A hotkey, `/ctl` route or CLI twin.
    case control(Verb)
    /// A system line from the shell ("Shortcut control command S is taken."); it makes no session.
    case notice(String)
    case speech(SpeechSignal, utterance: Int)
    case timer(TimerID)
}

public enum Effect: Sendable, Equatable {
    case speak(utterance: Int, text: String, tier: Tier)
    case stop(tier: Tier)
    case earcon(Earcon)
    case after(seconds: Double, TimerID)
    /// The tier the self-test settled on, for the startup stamp and status.
    case settled(Tier)
    /// Persist the rate; engines use it from the next utterance.
    case setRate(Int)
    /// Persist the listening mode.
    case setMode(Mode)
    /// Hold the audio output open (on) or let it sleep (off).
    case keepAlive(Bool)
    case log(String)
}

public struct Item: Sendable, Equatable {
    public enum Kind: Sendable, Equatable {
        case text
        /// The announcement of the ask with this key.
        case ask(String)
        case receipt
    }

    public let seq: Int
    public let text: String
    public var kind: Kind = .text
    /// Its session's turn when queued: a reply is one turn's heard sentences.
    var turn = 0

    /// The key of the ask it announces.
    public var ask: String? { if case let .ask(key) = kind { key } else { nil } }
}

/// How much of a session Sonari hears: streamed prose, only Stop's
/// final text (no MessageDisplay), or `sonari say`.
public enum Fidelity: String, Codable, Sendable { case full, finals, direct }

public struct Turn: Sendable, Equatable {
    /// The `turn_id` of its first batch.
    public var id: String?
    /// The listening mode it started under; a mode change waits for the next turn.
    public var mode: Mode
    /// A main-agent MessageDisplay batch arrived (the Stop rule).
    public var sawProse = false
    /// The user's Esc: the rest of the turn is dropped.
    public var interrupted = false
    /// The drop came from hush: later text is counted.
    public var hushed = false
    /// `message_id:index` of its batches.
    public var seenKeys: Set<String> = []
    /// Messages with an assembler, in arrival order.
    var messages: [OpenMessage] = []

    /// Arrival order: another message's held partial goes first.
    mutating func feed(_ message: String, _ text: String, final: Bool) -> [String] {
        var out: [String] = []
        for i in messages.indices where messages[i].id != message { out += messages[i].assembler.flush() }
        let i = messages.firstIndex { $0.id == message } ?? {
            messages.append(OpenMessage(id: message))
            return messages.count - 1
        }()
        out += messages[i].assembler.feed(text, final: final)
        if final { messages.remove(at: i) }
        return out
    }

    /// Every open message's partial, in arrival order; the messages stay open.
    mutating func flushMessages() -> [String] {
        messages.indices.flatMap { messages[$0].assembler.flush() }
    }
}

struct OpenMessage: Sendable, Equatable {
    let id: String
    var assembler = Assembler()
}

public struct Session: Sendable, Equatable {
    public var label: String
    /// Lowest free from 1; nil for the direct session.
    public var number: Int?
    public var fidelity: Fidelity
    /// "final replies only" has been said (once per session).
    public var finalsSaid = false
    public var turn: Turn
    public var pending: [Item] = []
    /// Decisions waiting on the user, in arrival order.
    public var asks: [PendingAsk] = []
    /// The last Stop listed background tasks or session crons (`where`).
    public var background = false
    public var spoken = 0
    public var dropped = 0
    /// Its last reply's sentences as heard, for back, skip and replay; memory only.
    var reply: [Item] = []
    /// Turns opened so far (each `say` counts as one).
    var turns = 0
    public var lastEvent = 0.0
    /// SessionEnd arrived: read what is queued, then close.
    public var ending = false
    var flushGen = 0

    /// "Session 2, folder", or the label alone for the direct session.
    public var name: String { number.map { "Session \($0), \(label)" } ?? label }
    /// Its queued sentences, not counting ask lines and receipts.
    var queuedText: Int { pending.count { $0.kind == .text } }

    func askIndex(_ key: String) -> Int? { asks.firstIndex { $0.ask.key == key } }

    /// A sentence of a newer turn starts a new reply.
    mutating func hear(_ item: Item) {
        if reply.last?.turn != item.turn { reply = [] }
        reply.append(item)
    }

    mutating func newTurn(_ mode: Mode) {
        turn = Turn(mode: mode)
        turns += 1
    }
}

/// What an utterance is for; it decides what its failure or finish means.
public enum Role: Sendable, Equatable {
    /// The startup line: the speech ladder's self-test.
    case selfTest
    /// A system notice ("Speech failed.").
    case notice
    /// "Session N, folder." before the voice moves there.
    case announce(String)
    case session(String)
    /// An ask's announcement.
    case ask(String, key: String)
    /// "Session 1 answered.".
    case receipt(String)
    /// The answer to a control input.
    case reply
    /// A sentence of the session's last reply read again (back, replay).
    case again(String)

    /// The session an announcement or item belongs to.
    var session: String? {
        switch self {
        case let .session(s), let .announce(s), let .ask(s, _), let .receipt(s), let .again(s): s
        default: nil
        }
    }
}

public struct InFlight: Sendable, Equatable {
    public let id: Int
    public let text: String
    public let role: Role
    /// The queued item it came from, put back if a control cuts it.
    public let item: Item?
    public let tier: Tier
    /// When it was handed to the engine, and when it started.
    public let at: Double
    public var startedAt: Double?
    public var started: Bool { startedAt != nil }
}

public struct State: Sendable, Equatable {
    public static let startDeadline = 2.0

    /// Seconds per character at the slowest rate (100 wpm): twice the worst
    /// measured (a hex hash, 0.27 s/char). Characters, not words: a URL or
    /// hash is one word that takes seconds to spell out.
    static let secondsPerChar = 0.6

    /// Twice the slowest real reading, plus 5 s, so the deadline catches a
    /// hung engine and never cuts live speech.
    public static func finishDeadline(for text: String) -> Double {
        Double(text.count) * secondsPerChar + 5
    }

    /// The speaker's grace and the idle-partial flush: one constant.
    public static let grace = 2.5
    /// Silence after which a session with nothing queued is freed.
    public static let expiry = 7200.0
    /// How long an announcement waits for its message's final batch.
    public static let askHold = 0.3

    public var sessions: [String: Session] = [:]
    /// Sessions in first-seen order.
    public var order: [String] = []
    /// The session holding the voice.
    public var speaker: String?
    /// The session the listener last heard named (or typed in); a move elsewhere is announced.
    public var heardFrom: String?
    /// The running grace's token; while set, only the speaker may speak.
    public var grace: Int?
    public var nextTimer = 1
    /// Global listening mode, from config.
    public var mode: Mode
    public var inFlight: InFlight?
    /// System notices, spoken before any session text.
    public var notices: [String] = []
    /// Control replies, spoken before anything else.
    public var replies: [Line] = []
    /// The sentence the last verb answered, for the shell's `/ctl` reply.
    public var lastReply: String?
    /// Nothing is read until `jump`, `decision` or the user's submit.
    public var hushed = false
    public var hushedSession: String?
    /// Sentences hush dropped, said when it ends.
    public var hushDropped = 0
    /// Only replies and ask announcements play; text accrues.
    public var muted = false
    /// Words per minute (config).
    public var rate: Int
    /// back/replay: the reply sentence being read again, then the ones after it.
    var rewind: Rewind?
    public var plan = VoicePlan(requested: nil, tiers: Tier.allCases, identifiers: [:])
    public var tier: Tier = .av
    /// A self-test waits for the voice to be free; it never cuts.
    public var selfTestPending = false
    public var nextUtterance = 1
    public var nextSeq = 1
    public var duplicates = 0
    /// The current input's time.
    public var now = 0.0
    /// When each known hook event last reached `/claude` (doctor, status).
    public var lastHook: [String: Double] = [:]
    /// The last utterance finished (true) or failed (false); nil before any.
    public var lastUtterance: Bool?
    /// The first boot's time (a voice change boots again).
    public var startedAt: Double?

    /// The keep-alive runs while the last sound or event is this recent.
    public static let keepAliveFor = 1200.0
    /// The output is held open (Bluetooth keep-alive).
    public var keepAlive = false
    /// The last agent event, control or sound.
    public var lastActivity = 0.0
    var keepAliveArmed = false

    /// Sentences kept per session while muted.
    public static let muteCap = 2_000
    /// Sentences the cap dropped, said at unmute.
    public var muteDropped = 0

    public init(mode: Mode = .full, rate: Int = Config().rate) {
        self.mode = mode
        self.rate = Config.clampRate(rate)
    }

    public var pendingCount: Int { sessions.values.reduce(0) { $0 + $1.pending.count } }
}

struct Rewind: Sendable, Equatable {
    let session: String
    /// The index in the session's reply of the sentence playing or next.
    var next: Int
}

public func reduce(_ state: State, _ input: Input, at: Double) -> (State, [Effect]) {
    var s = state
    s.now = at
    var fx: [Effect] = []
    switch input {
    case let .boot(plan, startTier, speak):
        s.startedAt = s.startedAt ?? at
        s.plan = plan
        s.tier = startTier.flatMap { plan.tiers.contains($0) ? $0 : nil } ?? plan.tiers[0]
        s.selfTestPending = speak
        if !speak { fx.append(.settled(s.tier)) }

    case let .agent(e):
        s.lastActivity = at
        agent(&s, &fx, e, at)

    case let .control(verb):
        s.lastActivity = at
        control(&s, &fx, verb)

    case let .notice(text):
        s.notices.append(text)

    case .timer(.keepAlive):
        s.keepAliveArmed = false

    case let .speech(signal, id):
        guard var cur = s.inFlight, cur.id == id else { return (s, [.log("late-callback")]) }
        switch signal {
        case .started:
            cur.startedAt = at
            s.inFlight = cur
            return (s, fx)
        case let .finished(words):
            s.inFlight = nil
            s.lastUtterance = true
            if cur.role == .selfTest {
                // Callbacks without audio: the engine "spoke" a sentence it skipped
                //: too few words, or done in under half the time the line
                // takes at the fastest rate.
                let fastest = Double(wordCount(cur.text)) * 60 / Double(Config.rateRange.upperBound)
                let silent = (words.map { $0 * 2 < wordCount(cur.text) } ?? false) || at - (cur.startedAt ?? cur.at) < fastest / 2
                if silent { fx.append(.log("selftest-silent \(cur.tier.rawValue)")) }
                s.lastUtterance = !silent
                if retestOrSettle(&s, &fx, stepDown: silent) { return (s, fx) }
            } else if case let .session(session) = cur.role {
                s.sessions[session]?.spoken += 1
                if let item = cur.item { s.sessions[session]?.hear(item) }
            } else if case .again = cur.role {
                s.rewind?.next += 1
            }
            startGrace(&s, &fx, after: cur)
        case .failed:
            if fail(&s, &fx, cur) { return (s, fx) }
        }

    case let .timer(.startDeadline(id)):
        guard let cur = s.inFlight, cur.id == id, cur.role == .selfTest, !cur.started else { return (s, fx) }
        fx.append(.stop(tier: cur.tier))
        fx.append(.log("selftest-timeout \(cur.tier.rawValue)"))
        s.inFlight = nil
        s.lastUtterance = false
        if retestOrSettle(&s, &fx, stepDown: true) { return (s, fx) }

    case let .timer(.finishDeadline(id)):
        guard let cur = s.inFlight, cur.id == id else { return (s, fx) }
        fx.append(.stop(tier: cur.tier))
        if fail(&s, &fx, cur) { return (s, fx) }

    case let .timer(.grace(token)):
        guard s.grace == token else { return (s, fx) }
        s.grace = nil

    case let .timer(.askHold(id, key)):
        releaseHeld(&s, id, only: key)

    case let .timer(.flush(id, gen)):
        guard s.sessions[id]?.flushGen == gen else { return (s, fx) }
        flushPartials(&s, id)

    case let .timer(.expire(id)):
        guard let q = s.sessions[id], !q.ending else { return (s, fx) }
        let silent = at - q.lastEvent
        // A session with a pending ask never expires.
        if silent >= State.expiry && idle(s, id) && q.asks.isEmpty {
            remove(&s, id)
            fx.append(.log("expired"))
        } else {
            fx.append(.after(seconds: max(1, State.expiry - silent), .expire(session: id)))
        }
    }
    reap(&s)
    pump(&s, &fx)
    updateKeepAlive(&s, &fx)
    return (s, fx)
}

/// On while a Claude session exists and the last sound or event is under 20
/// minutes old; one re-check timer runs while it is on.
func updateKeepAlive(_ s: inout State, _ fx: inout [Effect]) {
    let left = State.keepAliveFor - (s.now - s.lastActivity)
    let want = left > 0 && s.sessions.values.contains { $0.number != nil }
    if want != s.keepAlive {
        s.keepAlive = want
        fx.append(.keepAlive(want))
    }
    if want && !s.keepAliveArmed {
        s.keepAliveArmed = true
        fx.append(.after(seconds: max(1, left), .keepAlive))
    }
}

/// Every earcon is a sound: a cold output is woken first, so the earcon is heard.
func earcon(_ s: inout State, _ fx: inout [Effect], _ e: Earcon) {
    touch(&s, &fx)
    fx.append(.earcon(e))
}

/// A sound now: the keep-alive's clock restarts, and a cold output is woken first.
func touch(_ s: inout State, _ fx: inout [Effect]) {
    s.lastActivity = s.now
    updateKeepAlive(&s, &fx)
}

let failureLine = "Speech failed."

public func startupLine(_ plan: VoicePlan, _ tier: Tier) -> String {
    if let requested = plan.requested, plan.fellBack {
        return "Sonari ready, \(tier.spokenName). Voice \(requested) not found, using the system voice."
    }
    return "Sonari ready, \(plan.spokenVoice), \(tier.spokenName)."
}

/// Words as every engine and the self-test count them.
public func wordCount(_ text: String) -> Int {
    text.split(whereSeparator: \.isWhitespace).count
}

/// Moves to the next tier of the plan; false at the floor.
func stepDown(_ s: inout State) -> Bool {
    guard let i = s.plan.tiers.firstIndex(of: s.tier), i + 1 < s.plan.tiers.count else { return false }
    s.tier = s.plan.tiers[i + 1]
    return true
}

/// The ladder's one rule: after a self-test, step down when asked and test the
/// new tier; otherwise (or at the floor) settle. True when a new test holds the voice.
func retestOrSettle(_ s: inout State, _ fx: inout [Effect], stepDown down: Bool) -> Bool {
    if down && stepDown(&s) {
        startSelfTest(&s, &fx)
        return true
    }
    fx.append(.settled(s.tier))
    return false
}

/// Failure sound, step down, "Speech failed." through the new tier; the failed
/// item is not replayed. True when a new self-test already holds the voice.
func fail(_ s: inout State, _ fx: inout [Effect], _ cur: InFlight) -> Bool {
    s.inFlight = nil
    s.lastUtterance = false
    s.rewind = nil
    earcon(&s, &fx, .failure)
    fx.append(.log("speech-failed \(cur.tier.rawValue)"))
    switch cur.role {
    case .selfTest:
        if retestOrSettle(&s, &fx, stepDown: true) { return true }
    case .notice:
        // A failing notice is not repeated.
        if stepDown(&s) { fx.append(.settled(s.tier)) }
        return false
    case .announce, .session, .ask, .receipt, .reply, .again:
        if case let .session(id) = cur.role { drop(&s, id, 1) }
        let moved = stepDown(&s)
        if moved { fx.append(.settled(s.tier)) }
        // A failed announcement is tried again on the next tier; at the
        // floor it waits for ⌃⌘D rather than fail in a loop.
        if case let .ask(id, key) = cur.role { unannounce(&s, cur, id, key, requeue: moved) }
        startGrace(&s, &fx, after: cur)
    }
    s.notices.insert(failureLine, at: 0)
    return false
}

func speak(_ s: inout State, _ fx: inout [Effect], _ text: String, _ role: Role, item: Item? = nil) {
    // A line that names its session (its move, an ask, a receipt), or a re-read
    // the user asked for, is heard from there; anything else heard in between means a
    // return must be named again.
    switch role {
    case let .announce(id), let .ask(id, _), let .receipt(id), let .again(id): s.heardFrom = id
    default: if role.session != s.heardFrom { s.heardFrom = nil }
    }
    let flight = InFlight(id: s.nextUtterance, text: text, role: role, item: item, tier: s.tier, at: s.now)
    s.nextUtterance += 1
    s.inFlight = flight
    touch(&s, &fx)  // before the first word, as before an earcon
    fx.append(.speak(utterance: flight.id, text: text, tier: flight.tier))
    fx.append(.after(seconds: State.finishDeadline(for: text), .finishDeadline(utterance: flight.id)))
}

/// The startup line goes out ahead of anything queued and arms the start
/// deadline. Only called when the voice is free.
func startSelfTest(_ s: inout State, _ fx: inout [Effect]) {
    s.selfTestPending = false
    speak(&s, &fx, startupLine(s.plan, s.tier), .selfTest)
    fx.append(.after(seconds: State.startDeadline, .startDeadline(utterance: s.inFlight!.id)))
}

/// At most one utterance in flight. Next: a pending self-test, notices,
/// the current speaker's queue; once its grace is over, or at once into
/// an idle fleet, the session whose oldest unheard item is oldest.
func pump(_ s: inout State, _ fx: inout [Effect]) {
    guard s.inFlight == nil else { return }
    if s.selfTestPending { return startSelfTest(&s, &fx) }
    if !s.replies.isEmpty {
        let r = s.replies.removeFirst()
        if case let .ask(id, key) = r.role {
            // A `decision` line for an ask that ended while it waited is not said.
            guard s.sessions[id]?.askIndex(key) != nil else { return pump(&s, &fx) }
            startAnnouncement(&s, id, key)
        }
        return speak(&s, &fx, r.text, r.role)
    }
    // A rewind reads on under hush and mute too; then the live queue.
    if let r = s.rewind {
        if let reply = s.sessions[r.session]?.reply, r.next < reply.count {
            return speak(&s, &fx, reply[r.next].text, .again(r.session))
        }
        s.rewind = nil
    }
    // Asks still announce while muted; nothing while hushed.
    if s.hushed { return }
    if s.muted { return announceMuted(&s, &fx) }
    if !s.notices.isEmpty { return speak(&s, &fx, s.notices.removeFirst(), .notice) }
    var next = s.speaker.flatMap { s.sessions[$0]?.pending.isEmpty == false ? $0 : nil }
    if next == nil {
        guard s.grace == nil else { return }
        next = keepGoing(s)
    }
    guard let id = next else { return }
    takeVoice(&s, id)
    let q = s.sessions[id]!
    // An ask or receipt names its session itself.
    if q.number != nil && s.heardFrom != id && q.pending.first?.kind == .text {
        return speak(&s, &fx, q.name + ".", .announce(id))
    }
    sayItem(&s, &fx, id, s.sessions[id]!.pending.removeFirst())
}

/// The session with the oldest queued ask announcement, else the one
/// whose oldest unheard item is oldest.
func keepGoing(_ s: State) -> String? {
    func head(_ id: String) -> Int { s.sessions[id]!.pending[0].seq }
    return oldestAsk(s)?.id ?? s.order.filter { !s.sessions[$0]!.pending.isEmpty }.min { head($0) < head($1) }
}

/// The oldest queued ask announcement in any session, and its index there.
func oldestAsk(_ s: State) -> (id: String, index: Int)? {
    s.order.compactMap { id in s.sessions[id]!.pending.firstIndex { $0.ask != nil }.map { (id: id, index: $0) } }
        .min { s.sessions[$0.id]!.pending[$0.index].seq < s.sessions[$1.id]!.pending[$1.index].seq }
}

/// The voice moves to `id` now, with no grace running.
func takeVoice(_ s: inout State, _ id: String) {
    s.speaker = id
    s.grace = nil
}

func sayItem(_ s: inout State, _ fx: inout [Effect], _ id: String, _ item: Item) {
    switch item.kind {
    case .text:
        speak(&s, &fx, item.text, .session(id), item: item)
    case let .ask(key):
        startAnnouncement(&s, id, key)
        speak(&s, &fx, item.text, .ask(id, key: key), item: item)
    case .receipt:
        speak(&s, &fx, item.text, .receipt(id), item: item)
    }
}

/// When the speaker's queue runs dry, it keeps the voice for the grace.
func startGrace(_ s: inout State, _ fx: inout [Effect], after cur: InFlight) {
    guard let id = cur.role.session, id == s.speaker, s.sessions[id]?.pending.isEmpty ?? true else { return }
    armGrace(&s, &fx)
}

/// Holds the voice for the speaker; a stale token's timer is ignored.
func armGrace(_ s: inout State, _ fx: inout [Effect]) {
    let token = s.nextTimer
    s.nextTimer += 1
    s.grace = token
    fx.append(.after(seconds: State.grace, .grace(token)))
}
