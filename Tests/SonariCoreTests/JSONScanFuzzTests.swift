import Foundation
import Testing
@testable import SonariCore

/// Seeded differential fuzz of `JSONMembers.scan` and `ClaudeAdapter` against
/// JSONSerialization (a body malformed only inside a
/// payload value is accepted). Every case has its own seed, so a failure names
/// the case and reruns exactly: `case seed 12345`.
@Suite struct JSONScanFuzzTests {
    static let valid = 2_000
    static let mutated = 2_500
    static let damaged = 1_500
    static let payload = Set(ClaudeAdapter.Body.payload)

    // MARK: Generator

    indirect enum J {
        case obj([(String, J)]), arr([J]), str(String), num(String), bool(Bool), null
    }

    /// A body as written, with where each top-level member landed.
    struct Written {
        var bytes: [UInt8] = []
        var members: [(key: String, keyRange: Range<Int>, value: Range<Int>)] = []
        var text: String { String(decoding: bytes, as: UTF8.self) }
    }

    struct Fuzz {
        var rng: SplitMix64
        var out: [UInt8] = []
        init(seed: UInt64) { rng = SplitMix64(seed: seed) }

        mutating func chance(_ n: Int) -> Bool { Int.random(in: 0..<n, using: &rng) == 0 }
        mutating func pick<T>(_ a: [T]) -> T { a[Int.random(in: 0..<a.count, using: &rng)] }
        mutating func raw(_ s: String) { out += Array(s.utf8) }

        // MARK: Writing

        /// Every JSON whitespace byte, between any two tokens.
        mutating func ws() {
            guard chance(3) else { return }
            for _ in 0..<Int.random(in: 1...3, using: &rng) { out.append(pick([0x20, 0x09, 0x0A, 0x0D])) }
        }

        mutating func unicodeEscape(_ v: UInt32) {
            let hex = String(v, radix: 16, uppercase: chance(2))
            raw("\\u" + String(repeating: "0", count: 4 - hex.count) + hex)
        }

        mutating func scalar(_ u: Unicode.Scalar, escapes: Bool) {
            switch u.value {
            case 0x22: raw("\\\"")
            case 0x5C: raw("\\\\")
            case 0x2F: raw(escapes && chance(2) ? "\\/" : "/")
            case 0x08: raw("\\b")
            case 0x09: raw("\\t")
            case 0x0A: raw("\\n")
            case 0x0C: raw("\\f")
            case 0x0D: raw("\\r")
            case 0..<0x20: unicodeEscape(u.value)
            case 0x20..<0x80:
                if escapes && chance(12) { unicodeEscape(u.value) } else { out.append(UInt8(u.value)) }
            case 0x80..<0x10000:
                if escapes && chance(3) { unicodeEscape(u.value) } else { raw(String(u)) }
            default:
                if escapes && chance(2) {
                    let v = u.value - 0x10000
                    unicodeEscape(0xD800 + (v >> 10))
                    unicodeEscape(0xDC00 + (v & 0x3FF))
                } else { raw(String(u)) }
            }
        }

        /// `escapes: false` for the field names the adapter reads: Claude Code
        /// never escapes them (see `escapedPayloadKeyIsNotFound`).
        mutating func string(_ s: String, escapes: Bool = true) {
            out.append(0x22)
            for u in s.unicodeScalars { scalar(u, escapes: escapes) }
            out.append(0x22)
        }

        mutating func value(_ j: J) {
            switch j {
            case let .str(s): string(s)
            case let .num(n): raw(n)
            case let .bool(b): raw(b ? "true" : "false")
            case .null: raw("null")
            case let .arr(a):
                out.append(UInt8(ascii: "["))
                ws()
                for (i, e) in a.enumerated() {
                    if i > 0 { out.append(UInt8(ascii: ",")); ws() }
                    value(e)
                    ws()
                }
                out.append(UInt8(ascii: "]"))
            case let .obj(m):
                out.append(UInt8(ascii: "{"))
                ws()
                for (i, (k, v)) in m.enumerated() {
                    if i > 0 { out.append(UInt8(ascii: ",")); ws() }
                    string(k)
                    ws()
                    out.append(UInt8(ascii: ":"))
                    ws()
                    value(v)
                    ws()
                }
                out.append(UInt8(ascii: "}"))
            }
        }

        mutating func body(_ members: [(String, J)]) -> Written {
            out = []
            var w = Written()
            ws()
            out.append(UInt8(ascii: "{"))
            ws()
            for (i, (k, v)) in members.enumerated() {
                if i > 0 { out.append(UInt8(ascii: ",")); ws() }
                let k0 = out.count
                string(k, escapes: !Self.fields.contains(k))
                let k1 = out.count
                ws()
                out.append(UInt8(ascii: ":"))
                ws()
                let v0 = out.count
                value(v)
                w.members.append((k, k0..<k1, v0..<out.count))
                ws()
            }
            out.append(UInt8(ascii: "}"))
            ws()
            w.bytes = out
            return w
        }

        // MARK: Values

        static let fields: Set<String> = [
            "session_id", "hook_event_name", "cwd", "agent_id", "delta", "turn_id", "message_id", "index", "final",
            "last_assistant_message", "background_tasks", "session_crons", "error", "source", "notification_type",
            "message", "mcp_server_name", "elicitation_id", "tool_name", "tool_use_id", "tool_input", "tool_response",
        ]
        static let alphabet = ["a", "b", "Z", "0", "7", " ", "\"", "\\", "/", "{", "}", "[", "]", ",", ":", "\n", "\t",
                               "é", "日本", "😀", "\u{0}", "\u{1F}", "\u{7F}", "\u{2028}", "\u{FEFF}", "\u{FFFF}",
                               "\u{10FFFF}", "tool_input", "\\\"", "null"]
        static let keyPool = ["a", "b", "session_id", "tool_input", "tool_response", "hook_event_name", "questions",
                              "answers", "\"", "\\", "é", "", "k{", "]", "x y", "😀"]
        static let numbers = ["0", "-0", "7", "-12", "123456", "0.5", "-0.25", "1e2", "1E+2", "2.5e-3", "-1.5E10", "0e0",
                              "100", "3.14159", "1e-5", "999999999999"]

        mutating func string() -> String {
            (0..<Int.random(in: 0...10, using: &rng)).map { _ in pick(Self.alphabet) }.joined()
        }

        mutating func json(_ depth: Int) -> J {
            switch Int.random(in: 0..<(depth > 0 ? 9 : 5), using: &rng) {
            case 0: return .str(string())
            case 1: return .num(pick(Self.numbers))
            case 2: return .bool(chance(2))
            case 3: return .null
            case 4: return .str("")
            case 5, 6: return .obj((0..<Int.random(in: 0...4, using: &rng)).map { _ in (pick(Self.keyPool), json(depth - 1)) })
            default: return .arr((0..<Int.random(in: 0...4, using: &rng)).map { _ in json(depth - 1) })
            }
        }

        /// A hook-shaped body: the fields Claude.swift reads, each with a
        /// plausible value or a random one, plus decoys and duplicates.
        mutating func hook() -> [(String, J)] {
            let events = ["MessageDisplay", "UserPromptSubmit", "Stop", "StopFailure", "Interrupt", "SessionEnd", "PreToolUse",
                          "PermissionRequest", "PostToolUse", "PostToolUseFailure", "PermissionDenied", "Elicitation",
                          "ElicitationResult", "Notification", "SubagentStop", ""]
            let tool = pick(["Bash", "AskUserQuestion", "AskUserQuestion", "ExitPlanMode", "Read", "mcp__x__y", ""])
            let question = pick(["Q?", "Pick one", "Ünï?", "a/b"])
            var m: [(String, J)] = []
            if !chance(25) { m.append(("hook_event_name", .str(pick(events)))) }
            if !chance(12) { m.append(("session_id", chance(15) ? pick([.str(""), .num("5"), .null]) : .str(pick(["s1", "s2", "sess-é"])))) }
            if !chance(5) { m.append(("cwd", chance(8) ? .num("1") : .str(pick(["/Users/n/proj", "/", "", "/a/b c/é", "rel"])))) }
            if chance(6) { m.append(("agent_id", .str(pick(["", "ag1"])))) }
            let plain: [(String, [J])] = [
                ("delta", [.str(string()), .str("")]), ("turn_id", [.str("t1"), .null]),
                ("message_id", [.str("m1")]), ("index", [.num("0"), .num("3"), .num("1e2"), .num("1.5"), .str("x")]),
                ("final", [.bool(true), .bool(false), .num("0")]),
                ("last_assistant_message", [.str(string())]),
                ("background_tasks", [.arr([]), .arr([.str("x")]), .obj([]), .obj([("a", .null)]), .null]),
                ("session_crons", [.arr([]), .arr([.num("1")]), .str("x")]),
                ("error", [.str("rate_limit"), .num("1")]), ("source", [.str("user"), .str("system")]),
                ("notification_type", [.str("permission_prompt"), .str("elicitation_dialog"), .str("quota_auto_resume_stale"), .str("idle")]),
                ("message", [.str(string())]), ("mcp_server_name", [.str("srv"), .str("")]),
                ("elicitation_id", [.str("e1"), .num("4")]), ("tool_use_id", [.str("tu1"), .str("tu2")]),
            ]
            for (k, options) in plain where chance(2) { m.append((k, pick(options))) }
            if !chance(8) { m.append(("tool_name", .str(tool))) }
            let options = J.arr([.obj([("label", .str("A")), ("description", .str(string()))]), .obj([("label", .str("B"))])])
            let input: J = switch tool {
            case "AskUserQuestion": .obj([("questions", .arr([.obj([("question", .str(question)), ("options", options)])]))])
            case "Bash": .obj([("command", .str("rm -rf x\n" + string())), ("description", .str(pick(["Clean", "", string()])))])
            default: json(4)
            }
            if !chance(6) { m.append(("tool_input", chance(10) ? json(3) : input)) }
            if chance(2) {
                let response: J = tool == "AskUserQuestion" && !chance(3)
                    ? .obj([("answers", .obj([(question, .str("A"))]))]) : (chance(3) ? .str(string()) : json(4))
                m.append(("tool_response", response))
            }
            for _ in 0..<Int.random(in: 0...3, using: &rng) { m.append((pick(Self.keyPool), json(3))) }
            m.shuffle(using: &rng)
            // Duplicated keys: JSONSerialization keeps the first, so the adapter's payload fields must too.
            if !m.isEmpty && chance(5) {
                for _ in 0..<Int.random(in: 1...2, using: &rng) {
                    let k = pick(m).0
                    m.insert((k, k == "tool_input" || k == "tool_response" ? json(3) : json(1)),
                             at: Int.random(in: 0...m.count, using: &rng))
                }
            }
            return m
        }

        // MARK: Mutating

        mutating func mutate(_ original: [UInt8]) -> [UInt8] {
            var b = original
            let stray: [UInt8] = Array("\"\\[]{},:".utf8)
            for _ in 0..<Int.random(in: 1...3, using: &rng) where !b.isEmpty {
                let p = Int.random(in: 0..<b.count, using: &rng)
                switch Int.random(in: 0..<7, using: &rng) {
                case 0: b = Array(b[..<p])
                case 1: b[p] ^= 1 << UInt8.random(in: 0..<8, using: &rng)
                case 2: b[p] = UInt8.random(in: 0...255, using: &rng)
                case 3: b.insert(pick(stray), at: p)
                case 4: b.remove(at: p)
                case 5: b.insert(contentsOf: Array(pick(["\\\"", "\\", "\"\"", "[}", "{]", "\\u00", "\\ud800"]).utf8), at: p)
                default: b.insert(UInt8.random(in: 0...255, using: &rng), at: p)
                }
            }
            return b
        }
    }

    // MARK: Oracles

    /// Equal parses; NSObject equality (type-blind between true and 1, but both
    /// sides come from the same bytes, so a wrong range shows up elsewhere).
    static func same(_ a: Any?, _ b: Any?) -> Bool {
        switch (a, b) {
        case (nil, nil): true
        case let (a?, b?): (a as AnyObject).isEqual(b)
        default: false
        }
    }

    static func sameDict(_ a: [String: Any], _ b: [String: Any]) -> Bool {
        a.count == b.count && a.allSatisfy { same($0.value, b[$0.key]) }
    }

    static func parse(_ bytes: [UInt8]) -> [String: Any]? {
        try? JSONSerialization.jsonObject(with: Data(bytes)) as? [String: Any]
    }

    static func fragment(_ bytes: ArraySlice<UInt8>) -> Any? {
        try? JSONSerialization.jsonObject(with: Data(bytes), options: .fragmentsAllowed)
    }

    static func scan(_ bytes: [UInt8]) -> [JSONMembers.Member]? {
        bytes.withUnsafeBufferPointer(JSONMembers.scan)
    }

    /// Ranges inside the body, keys quoted, in order, not overlapping.
    static func wellFormed(_ members: [JSONMembers.Member], in count: Int) -> Bool {
        var at = 0
        for m in members {
            guard m.key.lowerBound >= at, m.key.count >= 2, m.key.upperBound <= m.value.lowerBound,
                  m.value.count >= 1, m.value.upperBound <= count else { return false }
            at = m.value.upperBound
        }
        return true
    }

    /// A comma with only whitespace before the next `}` or `]`: the one thing
    /// JSONSerialization accepts that JSON does not. Over-approximate (it also
    /// matches inside strings), which is fine for excusing a refusal.
    static func hasTrailingComma(_ bytes: [UInt8]) -> Bool {
        for (i, b) in bytes.enumerated() where b == UInt8(ascii: ",") {
            guard let next = bytes[(i + 1)...].first(where: { ![0x20, 0x09, 0x0A, 0x0D].contains($0) }) else { continue }
            if next == UInt8(ascii: "}") || next == UInt8(ascii: "]") { return true }
        }
        return false
    }

    /// The body with each payload value replaced by null, which is what the
    /// plan's "malformed only inside a payload value" means.
    static func withoutPayload(_ bytes: [UInt8], _ members: [JSONMembers.Member]) -> [UInt8] {
        var out = Array("{".utf8)
        for (i, m) in members.enumerated() {
            if i > 0 { out += ",".utf8 }
            let isPayload = payload.contains { bytes[m.key].elementsEqual("\"\($0)\"".utf8) }
            out += bytes[m.key] + ":".utf8 + (isPayload ? Array("null".utf8) : Array(bytes[m.value]))
        }
        return out + "}".utf8
    }

    static func events(_ bytes: [UInt8], matters: Bool) -> (name: String, events: [Event]) {
        ClaudeAdapter.events(bytes) { _, _ in matters }
    }

    static func show(_ bytes: [UInt8]) -> String {
        let s = String(decoding: bytes.prefix(300), as: UTF8.self)
        return s.debugDescription + (bytes.count > 300 ? "…(\(bytes.count) bytes)" : "")
    }

    static func report(_ failures: [String], _ what: String) {
        #expect(failures.isEmpty, "\(what): \(failures.count) failing; first: \(failures.prefix(3).joined(separator: "\n"))")
    }

    // MARK: Valid bodies

    /// 1. The scanner's member ranges are exactly what was written, parse to what
    /// JSONSerialization parses for the key, `Body` equals the full parse minus
    /// the payload fields, and the adapter gives the same events from the body
    /// as written as from a compact re-serialization of the full parse.
    @Test func validBodiesAgreeWithJSONSerialization() {
        var failures: [String] = []
        var withEvents = 0, kinds = Set<String>(), payloadBodies = 0
        for n in 0..<Self.valid {
            let seed = 0xA11CE &+ UInt64(n)
            var f = Fuzz(seed: seed)
            let w = f.body(f.hook())
            func fail(_ why: String) { failures.append("case seed \(seed): \(why) in \(Self.show(w.bytes))") }
            guard let full = Self.parse(w.bytes) else { fail("generator wrote invalid JSON"); continue }
            guard let members = Self.scan(w.bytes) else { fail("scan refused a valid body"); continue }
            guard Self.wellFormed(members, in: w.bytes.count) else { fail("ranges out of order or bounds"); continue }
            guard members.count == w.members.count,
                  zip(members, w.members).allSatisfy({ $0.key == $1.keyRange && $0.value == $1.value }) else {
                fail("member ranges differ from what was written"); continue
            }
            // Each key's first occurrence parses like the full parse (JSONSerialization keeps the
            // first of a duplicated key); the dictionary is the same size.
            var first: [String: Any] = [:]
            for m in members {
                guard let key = Self.fragment(w.bytes[m.key]) as? String, let value = Self.fragment(w.bytes[m.value]) else {
                    fail("a member does not parse"); continue
                }
                if first[key] == nil { first[key] = value }
            }
            if !Self.sameDict(first, full) { fail("members differ from the full parse") }
            // Body: small fields equal the full parse minus payloads; payloads parse on demand.
            guard let body = ClaudeAdapter.Body(w.bytes) else { fail("Body refused a valid body"); continue }
            if !Self.sameDict(body.o, full.filter { !Self.payload.contains($0.key) }) { fail("Body.o differs") }
            for key in Self.payload {
                if !Self.same(body.payload(key), full[key]) { fail("payload \(key) differs") }
                if full[key] != nil { payloadBodies += 1 }
            }
            // Events: as written vs the same body re-serialized without whitespace or escapes.
            guard let compact = try? JSONSerialization.data(withJSONObject: full, options: [.sortedKeys]) else {
                fail("cannot re-serialize"); continue
            }
            for matters in [true, false] {
                let a = Self.events(w.bytes, matters: matters), b = Self.events(Array(compact), matters: matters)
                if a.name != b.name || a.events != b.events { fail("events differ (matters \(matters)): \(a) vs \(b)") }
                if matters, !a.events.isEmpty { withEvents += 1; kinds.insert(a.name) }
            }
            let session = full["session_id"] as? String ?? ""
            let label = (full["cwd"] as? String ?? "").split(separator: "/").last.map(String.init) ?? "session"
            for e in Self.events(w.bytes, matters: true).events
            where e.session != session || e.label != label { fail("event session or label wrong: \(e)") }
        }
        Self.report(failures, "valid bodies")
        // The fuzz must reach the adapter's branches, not only the scanner's.
        #expect(withEvents > Self.valid / 3, "only \(withEvents) bodies gave events")
        #expect(kinds.count >= 10, "only \(kinds.sorted()) reached")
        #expect(payloadBodies > Self.valid / 2)
    }

    // MARK: Mutated bodies

    /// 2. Whatever the bytes, the scanner terminates, stays in bounds, and the
    /// adapter agrees with JSONSerialization: a body it accepts is valid JSON or
    /// malformed only inside a payload value.
    @Test func mutatedBodiesNeverCrashAndAgreeWithJSONSerialization() {
        var failures: [String] = []
        var scanTime = Duration.zero, scanned = 0, accepted = 0, acceptedAnyway = 0, refused = 0
        let clock = ContinuousClock()
        for n in 0..<Self.mutated {
            let seed = 0xB0B &+ UInt64(n)
            var f = Fuzz(seed: seed)
            let original = f.body(f.hook()).bytes
            let bytes = f.mutate(original)
            func fail(_ why: String) { failures.append("case seed \(seed): \(why) in \(Self.show(bytes))") }

            var members: [JSONMembers.Member]?
            scanTime += clock.measure { members = Self.scan(bytes) }
            scanned += 1
            if let members, !Self.wellFormed(members, in: bytes.count) { fail("scan ranges out of order or bounds"); continue }
            let body = ClaudeAdapter.Body(bytes)
            let (name, events) = Self.events(bytes, matters: true)
            let valid = Self.parse(bytes)

            if let valid {
                // A valid object is always accepted, and read like its compact form. The
                // one exception: JSONSerialization also takes a trailing comma, the scanner does not.
                guard members != nil, let body else {
                    if !Self.hasTrailingComma(bytes) { fail("a valid body was refused") }
                    continue
                }
                if !Self.sameDict(body.o, valid.filter { !Self.payload.contains($0.key) }) { fail("Body.o differs") }
                if let compact = try? JSONSerialization.data(withJSONObject: valid, options: [.sortedKeys]) {
                    let again = Self.events(Array(compact), matters: true)
                    if name != again.name || events != again.events { fail("events differ from the compact form") }
                }
                accepted += 1
            } else if let members, let body {
                // JSONSerialization refuses it, the adapter takes it: only because the
                // damage is inside a payload value.
                let rest = Self.withoutPayload(bytes, members)
                guard let restParsed = Self.parse(rest) else { fail("accepted, yet malformed outside its payload fields"); continue }
                if !Self.sameDict(body.o, restParsed.filter { !Self.payload.contains($0.key) }) { fail("Body.o differs from the body without its payload fields") }
                for key in Self.payload { _ = body.payload(key) }
                acceptedAnyway += 1
            } else {
                // Refused: no events.
                if !events.isEmpty || name != "invalid" { fail("refused body still gave \(name) \(events)") }
                refused += 1
            }
        }
        Self.report(failures, "mutated bodies")
        #expect(scanTime < .seconds(1), "scan took \(scanTime) for \(scanned) bodies")
        // The mutations must land in all three outcomes.
        #expect(accepted > 50 && acceptedAnyway > 50 && refused > 500, "outcomes \(accepted) \(acceptedAnyway) \(refused)")
    }

    /// A byte changed inside a payload value to one that is not structure
    /// (no quote, backslash, bracket, comma, colon or whitespace) cannot make
    /// the body malformed outside the payload: it is accepted, small fields intact.
    @Test func damageInsidePayloadValuesIsAccepted() {
        var failures: [String] = []
        var hit = 0
        let structure = Set(Array("\"\\[]{},: \t\n\r".utf8))
        for n in 0..<Self.damaged {
            let seed = 0xCAFE &+ UInt64(n)
            var f = Fuzz(seed: seed)
            let w = f.body(f.hook())
            let ranges = w.members.filter { Self.payload.contains($0.key) }.map(\.value)
            guard !ranges.isEmpty, let original = ClaudeAdapter.Body(w.bytes) else { continue }
            var bytes = w.bytes
            var changed = false
            for r in ranges {
                for _ in 0..<3 where !r.isEmpty {
                    let p = Int.random(in: r, using: &f.rng)
                    guard !structure.contains(bytes[p]) else { continue }
                    var b = UInt8.random(in: 0...255, using: &f.rng)
                    while structure.contains(b) { b = UInt8.random(in: 0...255, using: &f.rng) }
                    bytes[p] = b
                    changed = true
                }
            }
            guard changed else { continue }
            hit += 1
            guard let body = ClaudeAdapter.Body(bytes) else {
                failures.append("case seed \(seed): payload damage refused in \(Self.show(bytes))"); continue
            }
            if !Self.sameDict(body.o, original.o) { failures.append("case seed \(seed): small fields changed in \(Self.show(bytes))") }
            for key in Self.payload { _ = body.payload(key) }
            // Not a hook event with different small fields: the adapter says the same unless it read the payload.
            let a = Self.events(w.bytes, matters: false), b = Self.events(bytes, matters: false)
            if a.name != b.name || (a.events.count != b.events.count) {
                failures.append("case seed \(seed): events changed in \(Self.show(bytes))")
            }
        }
        Self.report(failures, "payload damage")
        #expect(hit > Self.damaged / 4, "only \(hit) bodies were damaged")
    }

    // MARK: Fixed shapes

    /// Escaped payload key: `tool_inp\u0075t` is `tool_input` to JSON, but the
    /// adapter matches key bytes, so it reads that body as having no tool_input.
    /// Claude Code never escapes its field names; this records the limit.
    @Test func escapedPayloadKeyIsNotFound() {
        let bytes = Array(#"{"session_id":"s","hook_event_name":"PermissionRequest","tool_name":"Bash","tool_inp\u0075t":{"command":"ls"}}"#.utf8)
        #expect(Self.parse(bytes)?["tool_input"] != nil)
        let body = ClaudeAdapter.Body(bytes)
        #expect(body != nil)
        #expect(body?.payload("tool_input") == nil)
    }

    /// JSONSerialization takes `{"a":1,}`; JSON does not, and the scanner follows JSON.
    @Test func trailingCommaIsRefused() {
        let bytes = Array(#"{"session_id":"s","hook_event_name":"UserPromptSubmit",}"#.utf8)
        #expect(Self.parse(bytes) != nil)
        #expect(Self.scan(bytes) == nil)
        #expect(Self.events(bytes, matters: true).events.isEmpty)
        #expect(!Self.events(Array(#"{"session_id":"s","hook_event_name":"UserPromptSubmit"}"#.utf8), matters: true).events.isEmpty)
    }

    @Test func notAnObjectIsRefused() {
        for s in ["", " ", "\n\t", "[]", "[{}]", "{", "}", "{}x", "{}{}", "\"x\"", "null", "{\"a\"}", "{\"a\":}", "{\"a\":1,}",
                  "{,}", "{\"a\" 1}", "{a:1}", "{\"a\":1 \"b\":2}", "\u{FEFF}{}", "{\"a\":\"x}"] {
            let bytes = Array(s.utf8)
            let scanned = Self.scan(bytes)
            // Whatever the scanner takes, the adapter must still make no events from it.
            if let scanned { #expect(Self.wellFormed(scanned, in: bytes.count), "\(s.debugDescription)") }
            #expect(Self.events(bytes, matters: true).events.isEmpty, "\(s.debugDescription)")
        }
        #expect(Self.scan([]) == nil)
        #expect(Self.scan(Array("  {  }\n".utf8))?.isEmpty == true)
    }

    /// The scan is one linear pass: big and hostile payloads finish at once, and
    /// nothing recurses.
    @Test func hostileBodiesScanInLinearTime() {
        let n = 250_000
        func body(_ value: [UInt8]) -> [UInt8] { Array(#"{"session_id":"s","tool_response":"#.utf8) + value + Array("}".utf8) }
        let q = UInt8(ascii: "\""), bs = UInt8(ascii: "\\")
        let cases: [(String, [UInt8], Bool)] = [
            ("escaped quotes", [q] + (0..<n).flatMap { _ in [bs, q] } + [q], true),
            ("backslashes", [q] + [UInt8](repeating: bs, count: n * 2) + [q], true),
            ("odd backslashes then quote", [q] + [UInt8](repeating: bs, count: n * 2 + 1) + [q], false),
            ("deep arrays", [UInt8](repeating: UInt8(ascii: "["), count: n) + [UInt8](repeating: UInt8(ascii: "]"), count: n), true),
            ("deep unclosed", [UInt8](repeating: UInt8(ascii: "{"), count: n), false),
            ("brackets in strings", [UInt8(ascii: "[")] + (0..<n / 2).flatMap { _ in [q, UInt8(ascii: "]"), q, UInt8(ascii: ",")] } + [q, q, UInt8(ascii: "]")], true),
            ("long scalar", [UInt8](repeating: UInt8(ascii: "7"), count: n * 4), true),
            ("quote soup", (0..<n).map { _ in [q, bs, UInt8(ascii: "{")].randomElement()! }, false),
        ]
        let clock = ContinuousClock()
        for (name, value, ok) in cases {
            let bytes = body(value)
            var members: [JSONMembers.Member]?
            let took = clock.measure { members = Self.scan(bytes) }
            #expect(took < .seconds(3), "\(name): \(took)")
            if ok { #expect(members?.count == 2, "\(name)") }
            if let members { #expect(Self.wellFormed(members, in: bytes.count), "\(name)") }
            // A deep or long payload is accepted by the adapter: it is never parsed up front.
            if ok { #expect(ClaudeAdapter.Body(bytes) != nil, "\(name)") }
        }
        // The same depth in a field the adapter parses is refused, not a crash.
        let deep = Array(#"{"session_id":"s","cwd":"#.utf8) + [UInt8](repeating: UInt8(ascii: "["), count: n)
            + [UInt8](repeating: UInt8(ascii: "]"), count: n) + Array("}".utf8)
        #expect(ClaudeAdapter.Body(deep) == nil)
    }
}
