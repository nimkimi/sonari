import Foundation
@testable import SonariCore

/// SplitMix64: a seeded generator with no dependency; a failing seed reruns exactly.
struct SplitMix64: RandomNumberGenerator {
    var state: UInt64
    init(seed: UInt64) { state = seed }
    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }
}

/// Drives the reducer like the shell does and records would-be audio.
struct Harness {
    var state = State()
    var at = 0.0
    var effects: [Effect] = []
    var texts: [Int: String] = [:]
    /// Every timer armed, in order; `drain` fires the due ones as time passes.
    var timers: [TimerID] = []
    /// The last `/claude` reply body.
    var reply: [UInt8] = []
    /// Utterances in the order a synth would have played them to the end.
    var heard: [String] = []

    @discardableResult
    mutating func send(_ input: Input) -> [Effect] {
        at += 0.1
        let (s, fx) = reduce(state, input, at: at)
        state = s
        record(fx)
        return fx
    }

    /// Plays the current utterance at a real pace (200 wpm).
    mutating func finishCurrent(words: Int? = nil) {
        guard let cur = state.inFlight else { return }
        send(.speech(.started, utterance: cur.id))
        at += Double(wordCount(cur.text)) * 0.3
        send(.speech(.finished(words: words), utterance: cur.id))
        heard.append(cur.text)
    }

    /// Plays everything out: finishes each utterance and lets graces and
    /// idle-partial flushes run out when the voice waits on them.
    mutating func drain() {
        for _ in 0..<10_000 {
            if state.inFlight != nil {
                finishCurrent()
            } else if !fire(\.runsOut) {
                return
            }
        }
    }

    /// Fires the oldest armed timer that matches, as the shell would once it is due.
    @discardableResult
    mutating func fire(_ match: (TimerID) -> Bool) -> Bool {
        guard let i = timers.firstIndex(where: match) else { return false }
        send(.timer(timers.remove(at: i)))
        return true
    }

    mutating func boot(_ plan: VoicePlan = VoiceResolver.plan(for: nil, voices: [])) {
        send(.boot(plan: plan, startTier: nil, speak: true))
        finishCurrent()
        heard.removeAll()
    }
}

extension Harness {
    mutating func record(_ fx: [Effect]) {
        effects += fx
        for case let .speak(id, text, _) in fx { texts[id] = text }
        for case let .after(_, t) in fx { timers.append(t) }
    }

    static func booted() -> Harness {
        var h = Harness()
        h.boot()
        return h
    }
}

extension TimerID {
    var isGrace: Bool { if case .grace = self { true } else { false } }
    var isFlush: Bool { if case .flush = self { true } else { false } }
    var isAskHold: Bool { if case .askHold = self { true } else { false } }
    /// The timers a drain lets run out: the voice waits on them.
    var runsOut: Bool { isGrace || isFlush || isAskHold }
}

extension Input {
    /// Text from a `sonari say`-like session: never numbered, never announced.
    static func say(_ session: String, _ text: String) -> Input {
        .agent(Event(session: session, label: session,
                     kind: .direct(text)))
    }
}

/// Hook JSON as Claude Code sends it, for adapter and scenario tests.
enum Hook {
    static func body(_ fields: [String: Any]) -> [UInt8] {
        Array(try! JSONSerialization.data(withJSONObject: fields))
    }

    static func display(_ session: String, _ delta: String, message: String = "m1", index: Int = 0,
                        final: Bool = false, turn: String = "t1", agent: String? = nil, cwd: String = "/p/app") -> [UInt8] {
        var f: [String: Any] = ["hook_event_name": "MessageDisplay", "session_id": session, "cwd": cwd,
                                "turn_id": turn, "message_id": message, "index": index, "final": final, "delta": delta]
        f["agent_id"] = agent
        return body(f)
    }

    static func event(_ name: String, _ session: String, cwd: String = "/p/app", _ extra: [String: Any] = [:]) -> [UInt8] {
        body(["hook_event_name": name, "session_id": session, "cwd": cwd].merging(extra) { _, b in b })
    }
}

extension Harness {
    /// One `/claude` request, as the shell runs it; the reply lands in `reply`.
    @discardableResult
    mutating func claude(_ body: [UInt8], child: Bool = false) -> [Effect] {
        at += 0.1
        let (s, fx, out) = handleClaude(state, body, child: child, at: at)
        state = s
        reply = out
        record(fx)
        return fx
    }
}
