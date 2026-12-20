import Foundation
import Testing
@testable import SonariCore

/// Seeded property runs over the reducer: 1,000 sequences of up to
/// 200 inputs over 4 Claude sessions plus `sonari say`, with batches, turns,
/// Stop, Interrupt, SessionEnd, stray callbacks and stale timers. A failure
/// names its seed.
@Suite struct PropertyTests {
    static let runs = 1_000

    /// The test's model of one session: what Sonari must accept from it.
    struct Model {
        var id: String
        var turn = 1
        var turnKeys: [String] = []
        var sawProse = false
        var interrupted = false
        /// Sonari has a session for it (an Esc of an unknown session is ignored).
        var known = false
        /// Its pending asks (key, type), in arrival order: what must stay reachable.
        var asks: [(key: String, type: Ask.Kind)] = []

        mutating func resolve(_ match: (Ask.Kind) -> Bool) { asks.removeAll { match($0.type) } }
        /// A new ask, unless an open ask folds it; true when it must sound.
        mutating func ask(_ key: String, _ type: Ask.Kind) -> Bool {
            guard !asks.contains(where: { $0.key == key }), type != .notice || asks.isEmpty else { return false }
            asks.append((key, type))
            return true
        }
    }

    struct Run {
        var h = Harness()
        /// The utterance a synth would be playing.
        var playing: Int?
        /// Words Sonari must accept per session id, in order.
        var accepted: [String: [String]] = [:]
        /// Words of every session utterance that left the voice (finished,
        /// failed or stopped), per session id, in order.
        var voiced: [String: [String]] = [:]
        var violations: [String] = []

        mutating func apply(_ input: Input) {
            track { $0.h.send(input) }
        }

        mutating func claude(_ body: [UInt8]) {
            track { r in
                let fx = r.h.claude(body)
                if !r.h.reply.isEmpty { r.violations.append("non-empty reply") }
                return fx
            }
        }

        /// Asks the model says the step created: each must sound.
        var expectSounds = 0
        /// The step is a control press: it must answer.
        var pressed = false

        /// The model says the next step creates an ask.
        mutating func expect(_ new: Bool) { if new { expectSounds += 1 } }

        mutating func press(_ verb: Verb) {
            pressed = true
            apply(.control(verb))
        }

        mutating func track(_ step: (inout Run) -> [Effect]) {
            let cur = h.state.inFlight
            let waiting = h.state.replies
            let fx = step(&self)
            let sounds = fx.filter { $0 == .earcon(.needsYou) }.count
            if sounds != expectSounds { violations.append("\(sounds) needsYou for \(expectSounds) new asks") }
            if pressed && !fx.contains(where: { if case .speak = $0 { true } else { false } }) && h.state.inFlight?.role != .selfTest {
                violations.append("a press made no sound")
            }
            let press = pressed
            (expectSounds, pressed) = (0, false)
            for e in fx {
                switch e {
                case let .speak(id, _, _):
                    if playing != nil { violations.append("speak \(id) while \(playing!) plays") }
                    playing = id
                case .stop:
                    playing = nil
                default: break
                }
            }
            // A sentence a control cut and put back, or restarted at once, is not voiced yet.
            if let cur, h.state.inFlight?.id != cur.id, case let .session(s) = cur.role,
               h.state.sessions[s]?.pending.first != cur.item, h.state.inFlight?.item != cur.item {
                voiced[s, default: []] += words(cur.text)
            }
            // A re-read is a deliberate repeat outside the queue's order, and only of text already voiced.
            if let now = h.state.inFlight, case let .again(s) = now.role,
               fx.contains(.speak(utterance: now.id, text: now.text, tier: now.tier)),
               !Set(voiced[s, default: []]).isSuperset(of: words(now.text)) {
                violations.append("re-read of unheard text")
            }
            // A press's own answer may name a session, also one that waited for the
            // startup line; anything else waits out hush and mute.
            if !press, let now = h.state.inFlight, !waiting.contains(Line(text: now.text, role: now.role)),
               fx.contains(.speak(utterance: now.id, text: now.text, tier: now.tier)) {
                let ask = if case .ask = now.role { true } else { false }
                let text = switch now.role { case .session, .receipt, .announce, .notice: true; default: false }
                if h.state.hushed && (text || ask) { violations.append("\(now.role) spoken while hushed") }
                if h.state.muted && text { violations.append("\(now.role) spoken while muted") }
            }
        }

        mutating func complete(_ signal: SpeechSignal) {
            guard let id = playing, h.state.inFlight?.id == id else { return }
            playing = nil
            apply(.speech(signal, utterance: id))
        }

        mutating func drain() {
            // Hush and mute end by the user's hand; then everything accepted must play.
            if h.state.hushed { press(.decision) }
            if h.state.muted { press(.stop) }
            for _ in 0..<10_000 {
                if playing != nil {
                    complete(.finished(words: nil))
                } else if let i = h.timers.firstIndex(where: \.runsOut) {
                    apply(.timer(h.timers.remove(at: i)))
                } else { return }
            }
        }
    }

    static func words(_ text: String) -> [String] {
        text.split { !$0.isLetter && !$0.isNumber }.map(String.init)
    }

    static func randomRun(seed: UInt64, interrupts: Bool) -> Run {
        var rng = SplitMix64(seed: seed)
        var r = Run()
        let mode = Mode.allCases[Int.random(in: 0..<3, using: &rng)]
        r.h.state = State(mode: mode)
        let plans = [
            VoiceResolver.plan(for: nil, voices: []),
            VoiceResolver.plan(for: "Test Voice", voices: [VoiceEntry(tier: .av, name: "Test Voice", identifier: "x"),
                                                        VoiceEntry(tier: .say, name: "Test Voice", identifier: "Test Voice")]),
        ]
        r.apply(.boot(plan: plans[Int.random(in: 0..<2, using: &rng)], startTier: nil, speak: Bool.random(using: &rng)))
        var models = (0..<4).map { Model(id: "s\($0)") }
        var n = 0
        func word() -> String { n += 1; return "w\(n)" }
        for _ in 0..<Int.random(in: 1...200, using: &rng) {
            let k = Int.random(in: 0..<4, using: &rng)
            var m = models[k]
            let choice = Int.random(in: 0..<27, using: &rng)
            // Any main-agent event but a Notification ends a notice ask; so does any decision.
            func main() { if m.known { m.resolve { $0 == .notice } } }
            switch choice {
            case 0...5:  // a MessageDisplay batch: whole lines, sometimes an unfinished sentence
                var key = "m\(Int.random(in: 0..<2, using: &rng)):\(m.turnKeys.count)"
                let dup = !m.turnKeys.isEmpty && Int.random(in: 0..<5, using: &rng) == 0
                if dup { key = m.turnKeys.randomElement(using: &rng)! }
                let parts = key.split(separator: ":")
                var lines: [String] = []
                for _ in 0..<Int.random(in: 1...3, using: &rng) {
                    lines.append(Bool.random(using: &rng) ? "\(word()) \(word())." : word())
                }
                let delta = lines.joined(separator: "\n") + "\n"
                main()
                if !dup {
                    m.turnKeys.append(key)
                    if !m.interrupted && mode == .full { r.accepted[m.id, default: []] += words(delta) }
                }
                m.sawProse = true
                r.claude(Hook.display(m.id, delta, message: String(parts[0]), index: Int(parts[1])!,
                                      final: Int.random(in: 0..<4, using: &rng) == 0, turn: "t\(m.turn)"))
            case 6:
                m.turn += 1
                (m.turnKeys, m.sawProse, m.interrupted) = ([], false, false)
                m.asks = []
                r.claude(Hook.event("UserPromptSubmit", m.id))
            case 7 where !m.interrupted:
                let last = "\(word()) \(word())."
                // A Stop closes the turn but keeps its keys and prose flag: only a submit
                // (the generator's only turn change) starts a new one.
                if mode == .finals || (mode == .full && !m.sawProse) { r.accepted[m.id, default: []] += words(last) }
                m.resolve { $0 == .permission || $0 == .notice }
                main()
                r.claude(Hook.event("Stop", m.id, ["last_assistant_message": last]))
            case 8 where interrupts:
                let user = Bool.random(using: &rng)
                if user && m.known { m.interrupted = true }
                if m.known { m.asks = [] }
                r.claude(Hook.event("Interrupt", m.id, ["source": user ? "user" : "system"]))
            case 9 where Int.random(in: 0..<4, using: &rng) == 0:
                r.claude(Hook.event("SessionEnd", m.id))
                m = Model(id: m.id + "x")
            case 10:
                let text = "\(word()). \(word())"
                r.accepted["d", default: []] += words(text)
                r.apply(.say("d", text))
            case 11:
                if let cur = r.h.state.inFlight { r.apply(.speech(.started, utterance: cur.id)) }
            case 12...15:
                r.complete(.finished(words: Bool.random(using: &rng) ? nil : Int.random(in: 0...8, using: &rng)))
            case 16:
                if Int.random(in: 0..<6, using: &rng) == 0 { r.complete(.failed) } else {
                    // A late or stray callback for some earlier utterance.
                    let id = Int.random(in: 1...max(1, r.h.state.nextUtterance), using: &rng)
                    if id != r.playing { r.apply(.speech(.finished(words: nil), utterance: id)) }
                }
            case 17 where Int.random(in: 0..<8, using: &rng) == 0:
                r.apply(.boot(plan: plans[Int.random(in: 0..<2, using: &rng)], startTier: nil, speak: true))
            case 18:
                // Any armed timer, stale or not, as the shell fires every one eventually.
                if !r.h.timers.isEmpty {
                    r.apply(.timer(r.h.timers.remove(at: Int.random(in: 0..<r.h.timers.count, using: &rng))))
                }
            case 20:  // a question, sometimes from a subagent, sometimes again
                let id = m.asks.first { $0.type == .question }.map(\.key).flatMap { Bool.random(using: &rng) ? $0 : nil } ?? "q\(word())"
                let agent = Bool.random(using: &rng) ? "sub" : nil
                // A decision, a subagent's too, replaces a notice ask.
                if m.known { m.resolve { $0 == .notice } }
                r.expect(m.ask(id, .question))
                r.claude(Hook.question(m.id, id: id, agent: agent))
                m.known = true
            case 21:
                let c = "c\(Int.random(in: 0..<2, using: &rng))"
                main()
                r.expect(m.ask(Ask.permissionKey("Bash", #"{"command":"\#(c)"}"#), .permission))
                r.claude(Hook.permission(m.id, c))
            case 22:
                let id = m.asks.first { $0.type == .question }?.key ?? "q0"
                main()
                m.asks.removeAll { $0.key == id }
                r.claude(Hook.answered(m.id, id: id, answer: "A"))
            case 23:
                let c = "c\(Int.random(in: 0..<2, using: &rng))"
                main()
                m.asks.removeAll { $0.key == Ask.permissionKey("Bash", #"{"command":"\#(c)"}"#) }
                r.claude(Hook.tool(["PostToolUse", "PostToolUseFailure", "PermissionDenied"].randomElement(using: &rng)!, m.id, c))
            case 24:
                r.expect(m.ask("notice", .notice))
                r.claude(Hook.notification(m.id, cwd: "/p/app"))
                m.known = true
            case 25, 26:
                var verbs: [Verb] = [.back, .skip, .replay, .where, .jump, .decision, .rateUp, .rate(300), .stop]
                if interrupts { verbs.append(.hush) }
                r.press(verbs.randomElement(using: &rng)!)
            default:
                guard let cur = r.h.state.inFlight else { break }
                r.apply(.timer(Bool.random(using: &rng) ? .startDeadline(utterance: cur.id) : .finishDeadline(utterance: cur.id)))
            }
            if (0...7).contains(choice) || choice == 21 { m.known = true }
            models[k] = m
            // Every pending ask stays reachable until resolved.
            for model in models where model.known {
                let keys = r.h.state.sessions[model.id]?.asks.map(\.ask.key) ?? []
                if keys != model.asks.map(\.key) { r.violations.append("\(model.id): asks \(keys), model \(model.asks.map(\.key))") }
            }
            // An ask is `queued` exactly when one announcement item for it waits.
            for (id, q) in r.h.state.sessions {
                let items = q.pending.compactMap(\.ask), queued = q.asks.filter { $0.phase == .queued }.map(\.ask.key)
                if items.sorted() != queued.sorted() { r.violations.append("\(id): items \(items), queued \(queued)") }
            }
        }
        r.drain()
        // Past 2 h of silence, a session with a pending ask is still there.
        r.h.at += State.expiry + 1
        let due = r.h.timers.filter { if case .expire = $0 { true } else { false } }
        r.h.timers.removeAll { due.contains($0) }
        for t in due { r.apply(.timer(t)) }
        for model in models where !model.asks.isEmpty && r.h.state.sessions[model.id] == nil {
            r.violations.append("\(model.id): expired with a pending ask")
        }
        return r
    }

    @Test func oneVoiceCompleteInOrderExactlyOnce() {
        for seed in 1...UInt64(Self.runs) {
            let interrupts = seed % 3 == 0
            let r = Self.randomRun(seed: seed, interrupts: interrupts)
            #expect(r.violations.isEmpty, "seed \(seed): \(r.violations.prefix(3))")
            #expect(r.h.state.inFlight == nil && r.h.state.pendingCount == 0, "seed \(seed): did not drain")
            for id in Set(r.accepted.keys).union(r.voiced.keys) {
                let want = r.accepted[id, default: []]
                let got = r.voiced[id, default: []]
                if interrupts {
                    // An Esc drops what it cut; the rest stays in order, at most once.
                    var it = want.makeIterator()
                    let ordered = got.allSatisfy { w in while let x = it.next() { if x == w { return true } }; return false }
                    #expect(ordered, "seed \(seed) \(id): order or drop; got \(got) want \(want)")
                } else {
                    #expect(got == want, "seed \(seed) \(id): complete, in order, exactly once")
                }
            }
        }
    }

    /// Whatever arrives, the reply to `/claude` is empty.
    @Test func claudeReplyIsAlwaysEmpty() {
        var rng = SplitMix64(seed: 7)
        let names = ["MessageDisplay", "UserPromptSubmit", "Stop", "StopFailure", "Interrupt", "SessionEnd",
                     "PreToolUse", "PermissionRequest", "Elicitation", "Nope", "PostToolUse", "PostToolUseFailure",
                     "PermissionDenied", "ElicitationResult", "Notification", "SubagentStop"]
        let values: [Any] = ["", "x", 1, -1, true, [Any](), ["a": 1], NSNull(), "user", 3.5, "AskUserQuestion", "ExitPlanMode",
                             "permission_prompt", "quota_auto_resume_stale", ["questions": [["question": "Q?", "options": [["label": "A"]]]]],
                             ["questions": "x"], ["answers": ["Q?": 1]], [["question": 2]]]
        var h = Harness()
        h.boot()
        for i in 0..<2_000 {
            var f: [String: Any] = ["hook_event_name": names.randomElement(using: &rng)!]
            for key in ["session_id", "cwd", "delta", "index", "final", "turn_id", "message_id", "agent_id", "source",
                        "error", "last_assistant_message", "background_tasks", "prompt", "decision", "tool_name",
                        "tool_input", "tool_use_id", "tool_response", "notification_type", "message", "mcp_server_name",
                        "elicitation_id", "reason"]
                where Bool.random(using: &rng) {
                f[key] = values.randomElement(using: &rng)!
            }
            if Bool.random(using: &rng) { f["session_id"] = "s\(i % 3)" }
            let body = i % 10 == 0 ? (0..<Int.random(in: 0...40, using: &rng)).map { _ in UInt8.random(in: 0...255, using: &rng) }
                                   : Hook.body(f)
            h.claude(body, child: i % 7 == 0)
            #expect(h.reply.isEmpty)
        }
    }
}
