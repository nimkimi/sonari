/// Decisions: what Claude waits on the user for, and how each ends.

public struct Ask: Sendable, Equatable {
    public enum Kind: String, Sendable { case question, plan, permission, elicitation, notice }

    public struct Question: Sendable, Equatable {
        public let text: String
        public let options: [String]
        public init(text: String, options: [String]) { self.text = text; self.options = options }
    }

    /// `tool_use_id` (question, plan), `perm:<tool>:<input hash>`, `elic:<server>:<id>`, or `notice`.
    public let key: String
    public let type: Kind
    /// Permission: "Bash, <description>"; elicitation: its message.
    public let prompt: String
    /// AskUserQuestion's questions, each with its option labels.
    public let questions: [Question]
    /// The tool, or the MCP server for an elicitation.
    public let tool: String?
    /// `tool_input` as canonical JSON.
    public let input: String?

    public init(key: String, type: Kind, prompt: String = "", questions: [Question] = [], tool: String? = nil,
                input: String? = nil) {
        (self.key, self.type, self.prompt, self.questions) = (key, type, prompt, questions)
        (self.tool, self.input) = (tool, input)
    }

    /// A permission's key: its tool and the FNV-1a hash of its canonical input,
    /// so the input is held once (in `input`), not twice.
    static func permissionKey(_ tool: String, _ input: String?) -> String {
        guard let input else { return "perm:\(tool):" }
        let hash = input.utf8.reduce(0xcbf2_9ce4_8422_2325 as UInt64) { ($0 ^ UInt64($1)) &* 0x0000_0100_0000_01b3 }
        return "perm:\(tool):" + String(hash, radix: 16)
    }
}

/// A tool call or elicitation that ended; it is matched to an ask.
public struct Resolution: Sendable, Equatable {
    public enum Outcome: Sendable, Equatable { case answered, allowed, denied, failed }

    public let toolUseID: String?
    public let tool: String?
    public let input: String?
    /// The MCP server of an ElicitationResult.
    public let server: String?
    public let outcome: Outcome
    /// The chosen labels of an AskUserQuestion.
    public let answer: String?

    public init(toolUseID: String? = nil, tool: String? = nil, input: String? = nil, server: String? = nil,
                outcome: Outcome, answer: String? = nil) {
        (self.toolUseID, self.tool, self.input, self.server, self.outcome, self.answer) = (toolUseID, tool, input, server, outcome, answer)
    }
}

public struct PendingAsk: Sendable, Equatable {
    public enum Phase: Sendable, Equatable {
        /// Waiting for its message's final batch.
        case held
        /// Not queued: Alerts, hush, or a cut at the floor tier.
        case idle
        /// Its announcement is an item in the session's queue.
        case queued
        /// Its announcement has started, so its end gets a receipt.
        case announced
    }

    public let ask: Ask
    /// Arrival order across sessions (`decision`).
    public let seq: Int
    public var phase: Phase
}

extension Event {
    /// Notification-made events never end a notice ask.
    var fromNotification: Bool {
        switch kind {
        case let .decision(a): a.type == .notice
        case .status(.notice): true
        default: false
        }
    }

    var isDecision: Bool { if case .decision = kind { true } else { false } }

    /// Ends asks with no receipt: a decision names the dialog a notice stood
    /// for, and an Esc or SessionEnd answered nothing.
    var withdraws: Bool {
        switch kind {
        case .decision, .status(.interrupted), .status(.ended): true
        default: false
        }
    }
}

/// The tools whose PermissionRequest repeats their own open ask.
let askTools: Set<String> = ["AskUserQuestion", "ExitPlanMode"]

/// A new ask sounds at once; its announcement follows the
/// session's prose, after the message still streaming when it arrived.
func decide(_ s: inout State, _ fx: inout [Effect], _ e: Event, _ ask: Ask) {
    let asks = s.sessions[e.session]!.asks
    let folded = s.sessions[e.session]!.askIndex(ask.key) != nil
        || (ask.type == .permission && askTools.contains(ask.tool ?? "") && asks.contains { $0.ask.tool == ask.tool })
        || (ask.type == .notice && !asks.isEmpty)
    guard !folded else { return fx.append(.log("ask-duplicate")) }
    earcon(&s, &fx, .needsYou)
    if !e.subagent { flushPartials(&s, e.session) }
    let p = PendingAsk(ask: ask, seq: s.nextSeq, phase: s.sessions[e.session]!.turn.messages.isEmpty ? .idle : .held)
    s.nextSeq += 1
    s.sessions[e.session]!.asks.append(p)
    if p.phase == .held {
        fx.append(.after(seconds: State.askHold, .askHold(session: e.session, key: ask.key)))
    } else {
        queueAnnouncement(&s, e.session, ask.key)
    }
}

/// Held announcements (or only `key`'s) go out after the prose flushed now.
func releaseHeld(_ s: inout State, _ id: String, only key: String? = nil) {
    func releases(_ p: PendingAsk) -> Bool { p.phase == .held && (key == nil || p.ask.key == key) }
    guard s.sessions[id]?.asks.contains(where: releases) == true else { return }
    flushPartials(&s, id)
    for i in s.sessions[id]!.asks.indices where releases(s.sessions[id]!.asks[i]) {
        s.sessions[id]!.asks[i].phase = .idle
        queueAnnouncement(&s, id, s.sessions[id]!.asks[i].ask.key)
    }
}

/// The announcement is an item in the session's queue, so prose before it is
/// heard first. Alerts never queue it (⌃⌘D reads it); while hushed a new ask
/// only sounds. `force`: `jump` queues it anyway.
func queueAnnouncement(_ s: inout State, _ id: String, _ key: String, force: Bool = false) {
    guard let q = s.sessions[id], let i = q.askIndex(key),
          force || (q.turn.mode != .alerts && !s.hushed) else { return }
    s.sessions[id]!.asks[i].phase = .queued
    s.sessions[id]!.pending.append(Item(seq: s.nextSeq, text: announcement(q.asks[i].ask, q), kind: .ask(key)))
    s.nextSeq += 1
}

/// An ask's line starts: from now on its end gets a receipt.
func startAnnouncement(_ s: inout State, _ id: String, _ key: String) {
    guard let i = s.sessions[id]?.askIndex(key) else { return }
    s.sessions[id]!.asks[i].phase = .announced
    s.sessions[id]!.pending.removeAll { $0.kind == .ask(key) }
}

/// An ask line cut or failed before its end is not announced; `requeue` puts
/// it back at the head of its queue. Only the ask being announced, not a later
/// one that reuses its key after it ended.
func unannounce(_ s: inout State, _ cur: InFlight, _ id: String, _ key: String, requeue: Bool) {
    guard let i = s.sessions[id]?.asks.firstIndex(where: { $0.ask.key == key && $0.phase == .announced }) else { return }
    s.sessions[id]!.asks[i].phase = requeue ? .queued : .idle
    // A `decision` answer has no queued item: make one.
    let item = cur.item ?? Item(seq: s.sessions[id]!.asks[i].seq, text: cur.text, kind: .ask(key))
    if requeue { s.sessions[id]!.pending.insert(item, at: 0) }
}

/// Questions and plans by exact tool_use_id, permissions by equal tool and
/// input, elicitations by server; never "any PostToolUse".
func resolve(_ s: inout State, _ id: String, _ r: Resolution) {
    resolveAll(&s, id, r) { a in
        switch a.type {
        case .question, .plan: a.key == r.toolUseID
        case .permission: r.tool != nil && a.tool == r.tool && a.input == r.input
        case .elicitation: r.server != nil && a.tool == r.server
        case .notice: false
        }
    }
}

/// Ends the matching asks: an announced one gets a receipt, an unannounced
/// one (or any, when `quiet`) is withdrawn quietly. No resolution: a fallback.
func resolveAll(_ s: inout State, _ id: String, _ r: Resolution? = nil, quiet: Bool = false, _ match: (Ask) -> Bool) {
    guard let ended = s.sessions[id]?.asks.filter({ match($0.ask) }), !ended.isEmpty else { return }
    s.sessions[id]!.asks.removeAll { match($0.ask) }
    for p in ended {
        if p.phase == .announced && !quiet {
            s.sessions[id]!.pending.append(Item(seq: s.nextSeq, text: receipt(p.ask, r, s.sessions[id]!), kind: .receipt))
            s.nextSeq += 1
        } else {
            s.sessions[id]!.pending.removeAll { $0.kind == .ask(p.ask.key) }
        }
    }
}

/// Announcement wording.
func announcement(_ a: Ask, _ q: Session) -> String {
    let who = q.number.map { "session \($0), \(q.label)" } ?? q.label
    switch a.type {
    case .question:
        let body = a.questions.map { question in
            ([sentence(question.text)] + question.options.enumerated().map { "Option \(numberWord($0 + 1)): " + sentence($1) })
                .joined(separator: " ")
        }
        return (["Question, \(who):"] + body + ["Choose by number."]).joined(separator: " ")
    case .plan: return "Plan, \(who). Review it at the terminal."
    case .permission: return "Permission, \(who): \(sentence(a.prompt)) Answer at the terminal."
    case .elicitation: return "Input, \(who): \(sentence(a.prompt)) Answer at the terminal."
    case .notice: return "\(q.name) needs you at the terminal."
    }
}

/// Receipts. A fallback (no resolution) says only "answered".
func receipt(_ a: Ask, _ r: Resolution?, _ q: Session) -> String {
    let who = q.number.map { "Session \($0)" } ?? q.label
    switch (a.type, r?.outcome) {
    case (_, .denied?): return "\(who) denied by auto mode."
    case (.plan, .allowed?): return "\(who) plan approved."
    case (.permission, .allowed?), (.permission, .failed?): return "\(who) allowed."
    default: return r?.answer.map { "\(who) answered: \(sentence(Text.normalize($0)))" } ?? "\(who) answered."
    }
}

/// Normalised, ending in a full stop unless it already ends a sentence.
func sentence(_ text: String) -> String {
    let t = Text.normalize(text.split(separator: "\n").joined(separator: " "))
    return t.last.map { ".?!".contains($0) } == true ? t : t + "."
}

func numberWord(_ n: Int) -> String {
    let words = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
    return n <= words.count ? words[n - 1] : String(n)
}
