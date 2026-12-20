/// Agent events into session queues: turns, modes, tiers, the Stop rule,
/// flushes, Interrupt, prompt submits, SessionEnd.

func agent(_ s: inout State, _ fx: inout [Effect], _ e: Event, _ at: Double) {
    if s.sessions[e.session] == nil {
        switch e.kind {
        // A subagent's decision is kept, even as the session's first event.
        case .decision: break
        case _ where e.subagent: return fx.append(.log("subagent-first"))
        // An end or Esc of a session never heard from says nothing; nothing to resolve.
        case .status(.ended), .status(.interrupted), .resolved: return
        default: break
        }
        open(&s, &fx, e)
    }
    s.sessions[e.session]!.lastEvent = at
    // A resumed session is live again.
    if e.kind != .status(.ended) { s.sessions[e.session]!.ending = false }
    // A notice ask ends with any later main-agent event but a Notification;
    // a named decision (a subagent's too) replaces it.
    if !e.fromNotification && (!e.subagent || e.isDecision) {
        resolveAll(&s, e.session, quiet: e.withdraws) { $0.type == .notice }
    }
    switch e.kind {
    case let .direct(text):
        s.sessions[e.session]!.turns += 1
        enqueue(&s, e.session, Assembler.sentences(in: text))
    case let .prose(text, turn, message, index, final):
        prose(&s, &fx, e, text: text, turn: turn, key: "\(message):\(index)", message: message, final: final)
        // A held announcement goes out once its message is complete.
        if s.sessions[e.session]!.turn.messages.isEmpty { releaseHeld(&s, e.session) }
    case let .final(text):
        finalText(&s, e, text)
    case let .status(status):
        // Turn boundaries come from the main agent only.
        guard !e.subagent else { return fx.append(.log("subagent-status")) }
        turnStatus(&s, &fx, e.session, status)
    case let .decision(ask):
        decide(&s, &fx, e, ask)
    case let .resolved(r):
        resolve(&s, e.session, r)
    }
}

/// A new session: the lowest free number, its folder as label.
func open(_ s: inout State, _ fx: inout [Effect], _ e: Event) {
    var number: Int?
    if case .direct = e.kind {} else {
        let used = Set(s.sessions.values.compactMap(\.number))
        number = (1...).first { !used.contains($0) }
        fx.append(.after(seconds: State.expiry, .expire(session: e.session)))
    }
    s.sessions[e.session] = Session(label: e.label, number: number, fidelity: number == nil ? .direct : .full,
                                    turn: Turn(mode: s.mode))
    s.order.append(e.session)
}

func prose(_ s: inout State, _ fx: inout [Effect], _ e: Event, text: String, turn: String?, key: String,
           message: String, final: Bool) {
    // Subagent prose is dropped; its decisions are not.
    guard !e.subagent else { return fx.append(.log("subagent-prose")) }
    var q = s.sessions[e.session]!
    q.fidelity = .full
    // Only a submit or a batch of a different turn starts a turn; a batch of the
    // same turn after its Stop reopens it, keeping its dedupe keys. After an
    // Esc with no turn id seen, the first id is taken as the cut turn's.
    let newTurn = turn != nil && q.turn.id != nil && turn != q.turn.id
    var out: [String] = []
    var hushed = 0
    if newTurn {
        let old = q.turn.flushMessages()  // arrival order: the old turn's partial first
        // A hushed turn's open partial was never to be read: it is counted.
        if q.turn.interrupted { hushed += q.turn.hushed ? old.count : 0 } else { out += old }
        q.newTurn(s.mode)
    }
    if q.turn.id == nil { q.turn.id = turn }
    q.turn.sawProse = true
    if q.turn.interrupted {
        // After the user's Esc the rest of that turn, a late batch included, is
        // dropped until the next submit or a batch of another turn. Hush counts what
        // the turn would have read: batches only under Full, through its own
        // assembler so a sentence split across batches counts once.
        if q.turn.hushed && q.turn.mode == .full && q.turn.seenKeys.insert(key).inserted {
            hushed += q.turn.feed(message, text, final: final).count
        }
        fx.append(.log("interrupted-batch"))
    } else if q.turn.mode == .full {
        if q.turn.seenKeys.insert(key).inserted {
            out += q.turn.feed(message, text, final: final)
            if q.turn.messages.contains(where: \.assembler.hasPartial) { armFlush(&q, &fx, e.session) }
        } else {
            s.duplicates += 1
            fx.append(.log("duplicate"))
        }
    }
    s.sessions[e.session] = q
    hushTail(&s, e.session, hushed)
    enqueue(&s, e.session, out)
}

/// A hushed turn's later text is counted; it is said when hush ends only
/// while hush lasts, so the tail after that counts in status alone.
func hushTail(_ s: inout State, _ id: String, _ n: Int) {
    drop(&s, id, n, cause: s.hushed ? .hush : .plain)
}

enum DropCause {
    /// The user's Esc, a failure: counted in status only.
    case plain
    /// Said when hush ends ("12 dropped.").
    case hush
    /// The mute cap: said at unmute.
    case mute
}

/// Every dropped sentence is counted, and hush's and the mute cap's are said later.
func drop(_ s: inout State, _ id: String, _ n: Int, cause: DropCause = .plain) {
    s.sessions[id]?.dropped += n
    switch cause {
    case .plain: break
    case .hush: s.hushDropped += n
    case .mute: s.muteDropped += n
    }
}

/// Stop's text is queued only under Finals, or under Full when no batch
/// arrived that turn (the session is then at the `finals` tier, said once).
func finalText(_ s: inout State, _ e: Event, _ text: String) {
    guard !e.subagent, var q = s.sessions[e.session] else { return }
    // A second Stop of the same turn (a Stop hook blocked the first) keeps its
    // `sawProse`, so a streamed reply is never read twice; after Esc it stays dropped.
    guard !q.turn.interrupted else {
        if q.turn.hushed && (q.turn.mode == .finals || (q.turn.mode == .full && !q.turn.sawProse)) {
            hushTail(&s, e.session, Assembler.sentences(in: text).count)
        }
        return
    }
    switch q.turn.mode {
    case .alerts: return
    case .full:
        guard !q.turn.sawProse, Text.speakable(text) else { return }
        q.fidelity = .finals
        if !q.finalsSaid {
            q.finalsSaid = true
            s.notices.append(q.name + ", final replies only.")
        }
    case .finals: break
    }
    s.sessions[e.session] = q
    enqueue(&s, e.session, Assembler.sentences(in: text))
}

func turnStatus(_ s: inout State, _ fx: inout [Effect], _ id: String, _ status: Event.Status) {
    if case let .notice(text) = status {
        // Not a turn boundary: no flush.
        s.notices.append(s.sessions[id]!.name + ": " + sentence(text))
        return
    }
    // Fallback resolutions, after Esc's drop so the receipt survives it.
    defer {
        switch status {
        case .turnStart: resolveAll(&s, id) { _ in true }
        case .interrupted, .ended: resolveAll(&s, id, quiet: true) { _ in true }
        case .turnDone: resolveAll(&s, id) { $0.type == .permission || $0.type == .notice }
        default: break
        }
    }
    if status == .interrupted(byUser: true) { return interrupt(&s, &fx, id) }
    flushPartials(&s, id)
    var q = s.sessions[id]!
    defer { s.sessions[id] = q }
    switch status {
    case .turnStart:
        q.newTurn(s.mode)
        // The user's act ends hush: a submit where they hushed, or in a session
        // that cannot submit on its own (no background work at its last Stop).
        if s.hushed && (s.hushedSession == id || !q.background) {
            s.sessions[id] = q
            if let dropped = endHush(&s) { s.notices.insert(dropped, at: 0) }
            q = s.sessions[id]!
        }
        // A submit takes the voice only if it is idle (nothing playing,
        // no speaker's grace running) or already theirs.
        if (s.inFlight == nil && s.grace == nil) || s.speaker == id {
            s.speaker = id
            s.heardFrom = id
            armGrace(&s, &fx)
        }
    case let .turnDone(background):
        q.background = background
        earcon(&s, &fx, .done)
    case let .error(kind):
        earcon(&s, &fx, .failure)
        s.notices.append(q.name + ": " + kind.replacingOccurrences(of: "_", with: " ") + ".")
    case .interrupted, .notice:
        break
    case .ended:
        q.ending = true
    }
}

/// Esc stops that session's speech, drops its queue and the rest of the turn.
func interrupt(_ s: inout State, _ fx: inout [Effect], _ id: String) {
    drop(&s, id, s.sessions[id]!.pending.count)
    s.sessions[id]!.pending = []
    s.sessions[id]!.turn.messages = []
    s.sessions[id]!.turn.interrupted = true
    if s.rewind?.session == id { s.rewind = nil }
    if let cur = s.inFlight, cur.role.session == id {
        fx.append(.stop(tier: cur.tier))
        s.inFlight = nil
        if cur.role == .session(id) { drop(&s, id, 1) }
        startGrace(&s, &fx, after: cur)
    }
}

/// The partial sentence of every open message is spoken; messages stay open.
func flushPartials(_ s: inout State, _ id: String) {
    guard let out = s.sessions[id]?.turn.flushMessages() else { return }
    // A hushed turn's open partial is counted, never queued.
    if s.sessions[id]!.turn.interrupted { return hushTail(&s, id, s.sessions[id]!.turn.hushed ? out.count : 0) }
    enqueue(&s, id, out)
}

/// A partial idle for the grace is flushed; a later batch supersedes the timer.
func armFlush(_ q: inout Session, _ fx: inout [Effect], _ id: String) {
    q.flushGen += 1
    fx.append(.after(seconds: State.grace, .flush(session: id, gen: q.flushGen)))
}

func enqueue(_ s: inout State, _ id: String, _ texts: [String]) {
    for t in texts {
        // While muted at most `muteCap` sentences accrue; the newest overflow is dropped.
        if s.muted && s.sessions[id]!.queuedText >= State.muteCap {
            drop(&s, id, 1, cause: .mute)
            continue
        }
        s.sessions[id]!.pending.append(Item(seq: s.nextSeq, text: t, turn: s.sessions[id]!.turns))
        s.nextSeq += 1
    }
}

/// A session that ended and has read everything is closed; its number is free.
func reap(_ s: inout State) {
    for id in s.order where s.sessions[id]!.ending && idle(s, id) {
        if let n = s.sessions[id]!.number { s.notices.append("Session \(n) closed.") }
        remove(&s, id)
    }
}

/// Nothing queued and nothing playing: the session may be freed.
func idle(_ s: State, _ id: String) -> Bool {
    s.sessions[id]!.pending.isEmpty && s.inFlight?.role.session != id
}

func remove(_ s: inout State, _ id: String) {
    s.sessions[id] = nil
    s.order.removeAll { $0 == id }
    if s.speaker == id { s.speaker = nil }
    if s.heardFrom == id { s.heardFrom = nil }
}
