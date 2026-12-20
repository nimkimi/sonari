import Carbon.HIToolbox
import Foundation
import Network
import Testing
import SonariCore
@testable import sonari

@Suite struct FilesTests {
    func tempDir() -> String {
        let d = NSTemporaryDirectory() + "sonari-lane-b-\(UUID().uuidString)"
        try! FileManager.default.createDirectory(atPath: d, withIntermediateDirectories: true)
        return d
    }

    @Test func writeIsRenameWithMode() throws {
        let d = tempDir()
        try Files.write(Data("x".utf8), to: d + "/sub/f", mode: 0o600)
        let attrs = try FileManager.default.attributesOfItem(atPath: d + "/sub/f")
        #expect((attrs[.posixPermissions] as? Int) == 0o600)
        #expect(try FileManager.default.contentsOfDirectory(atPath: d + "/sub") == ["f"])
        try Files.write(Data("y".utf8), to: d + "/sub/f")
        #expect(Files.read(d + "/sub/f") == Data("y".utf8))
    }

    @Test func tokenIs0600HexAndStable() throws {
        let paths = Paths(home: tempDir())
        let t = try Files.ensureToken(paths)
        #expect(t.count == 64 && t.allSatisfy { (48...57).contains($0) || (97...102).contains($0) })
        let attrs = try FileManager.default.attributesOfItem(atPath: paths.token)
        #expect((attrs[.posixPermissions] as? Int) == 0o600)
        #expect(try Files.ensureToken(paths) == t)
    }

    @Test func stampRoundTrip() {
        let p = tempDir() + "/s"
        Files.stamp(p, "say")
        let stamp = Files.readStamp(p)
        #expect(stamp?.value == "say" && (stamp?.age ?? 99) < 5)
        #expect(Files.readStamp(tempDir() + "/missing") == nil)
    }
}

/// Raw socket helpers for listener tests.
enum Raw {
    static func connect(_ port: Int) -> Int32 {
        let fd = socket(AF_INET, SOCK_STREAM, 0)
        var addr = sockaddr_in()
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = in_port_t(UInt16(port).bigEndian)
        addr.sin_addr.s_addr = inet_addr("127.0.0.1")
        _ = withUnsafePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.connect(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) }
        }
        var tv = timeval(tv_sec: 4, tv_usec: 0)
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
        return fd
    }

    static func send(_ fd: Int32, _ s: String) { _ = s.withCString { Darwin.send(fd, $0, strlen($0), 0) } }

    /// Reads to EOF; "" when the peer closed without a reply.
    static func readAll(_ fd: Int32) -> String {
        var out = [UInt8](); var buf = [UInt8](repeating: 0, count: 4096)
        while true { let n = recv(fd, &buf, buf.count, 0); if n <= 0 { break }; out += buf[0..<n] }
        close(fd)
        return String(decoding: out, as: UTF8.self)
    }
}

@MainActor
@Suite(.serialized) struct ListenerTests {
    static let token = Array(String(repeating: "ab", count: 32).utf8)

    func start() async throws -> (Listener, Int) {
        let l = try Listener(port: 0, token: Self.token) { head, route, body in
            (HTTP.response(200, Array("{\"path\":\"\(head.path)\",\"body\":\(body?.count ?? -1)}".utf8)), {})
        }
        let port = await withCheckedContinuation { (c: CheckedContinuation<Int, Never>) in
            l.start { r in if case let .success(p) = r { c.resume(returning: p) } else { c.resume(returning: -1) } }
        }
        try #require(port > 0)
        return (l, port)
    }

    nonisolated func request(_ port: Int, _ path: String, body: String = "{}") -> String {
        let fd = Raw.connect(port)
        Raw.send(fd, "POST \(path) HTTP/1.1\r\nHost: 127.0.0.1:\(port)\r\nX-Sonari-Token: \(String(repeating: "ab", count: 32))\r\n"
                 + "Content-Type: application/json\r\nContent-Length: \(body.utf8.count)\r\n\r\n\(body)")
        return Raw.readAll(fd)
    }

    func off(_ work: @escaping @Sendable () -> String) async -> String {
        await withCheckedContinuation { c in DispatchQueue.global().async { c.resume(returning: work()) } }
    }

    @Test func authenticatedRequestReachesHandler() async throws {
        let (l, port) = try await start()
        let reply = await off { self.request(port, "/say", body: "{\"text\":\"hi\"}") }
        #expect(reply.hasPrefix("HTTP/1.1 200 OK\r\n"))
        #expect(reply.hasSuffix("{\"path\":\"/say\",\"body\":13}"))
        withExtendedLifetime(l) {}
    }

    @Test func bodySplitAcrossWritesIsAssembled() async throws {
        let (l, port) = try await start()
        let reply = await off {
            let fd = Raw.connect(port)
            Raw.send(fd, "POST /say HTTP/1.1\r\nHost: 127.0.0.1:\(port)\r\nX-Sonari-Token: \(String(repeating: "ab", count: 32))\r\n")
            usleep(50_000)
            Raw.send(fd, "Content-Type: application/json\r\nContent-Length: 10\r\n\r\n{\"a\":")
            usleep(50_000)
            Raw.send(fd, "\"bc\"}")
            return Raw.readAll(fd)
        }
        #expect(reply.hasSuffix("\"body\":10}"))
        withExtendedLifetime(l) {}
    }

    @Test func badTokenIs403AndHandlerNotCalled() async throws {
        let (l, port) = try await start()
        let reply = await off {
            let fd = Raw.connect(port)
            Raw.send(fd, "GET /health HTTP/1.1\r\nHost: 127.0.0.1:\(port)\r\nX-Sonari-Token: nope\r\n\r\n")
            return Raw.readAll(fd)
        }
        #expect(reply == "HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        withExtendedLifetime(l) {}
    }

    @Test func slowClientIsCutAtDeadline() async throws {
        let (l, port) = try await start()
        let (reply, elapsed) = await withCheckedContinuation { (c: CheckedContinuation<(String, Double), Never>) in
            DispatchQueue.global().async {
                let t = Date()
                let fd = Raw.connect(port)
                Raw.send(fd, "GET /health HTTP/1.1\r\n")
                c.resume(returning: (Raw.readAll(fd), Date().timeIntervalSince(t)))
            }
        }
        #expect(reply.isEmpty)
        #expect(elapsed >= 1.8 && elapsed < 3.5)
        withExtendedLifetime(l) {}
    }

    /// A second app on a taken port must fail, so the bind-failure line runs
    /// and two queues never share a port.
    @Test func secondListenerOnSamePortFails() async throws {
        let (l, port) = try await start()
        let second = try Listener(port: port, token: Self.token) { _, _, _ in ([], {}) }
        let failed = await withCheckedContinuation { (c: CheckedContinuation<Bool, Never>) in
            second.start { r in if case .failure = r { c.resume(returning: true) } else { c.resume(returning: false) } }
        }
        #expect(failed)
        withExtendedLifetime(l) {}
    }

    /// 16 idle unauthenticated connections: a 17th closes the oldest, and an
    /// authenticated request still gets through.
    @Test func unauthenticatedCapClosesOldest() async throws {
        let (l, port) = try await start()
        let result = await off {
            let idle = (0..<Listener.unauthenticatedCap).map { _ in Raw.connect(port) }
            usleep(100_000)
            let extra = Raw.connect(port)
            usleep(100_000)
            let ok = self.request(port, "/x")
            let first = Raw.readAll(idle[0])  // closed by the listener: EOF before the 4 s timeout
            for fd in idle.dropFirst() + [extra] { close(fd) }
            return "\(first.isEmpty)|\(ok.hasPrefix("HTTP/1.1 200"))"
        }
        #expect(result == "true|true")
        withExtendedLifetime(l) {}
    }
}

@MainActor
@Suite struct RecorderEngineTests {
    @Test func reportsStartThenFinishInOrder() async {
        let e = RecorderEngine()
        var got: [String] = []
        await withCheckedContinuation { (c: CheckedContinuation<Void, Never>) in
            e.onSignal = { id, s in
                got.append("\(id) \(s)")
                if case .finished = s { c.resume() }
            }
            e.speak(id: 7, text: "one two three", voice: nil, wpm: 200)
        }
        #expect(got == ["7 started", "7 finished(words: Optional(3))"])
    }

    @Test func stopSilencesLateSignals() async {
        let e = RecorderEngine()
        var got: [String] = []
        e.onSignal = { id, s in got.append("\(id) \(s)") }
        e.speak(id: 1, text: "x", voice: nil, wpm: 200)
        e.stop()
        try? await Task.sleep(for: .milliseconds(50))
        #expect(got.isEmpty)
    }
}

@Suite struct HotkeyTests {
    @Test func chordMapsToCarbonCodeAndModifiers() {
        let f1 = Hotkeys.carbon(Chord.parse("ctrl+opt+shift+f1")!)
        #expect(f1.code == UInt32(kVK_F1) && f1.modifiers == UInt32(controlKey | optionKey | shiftKey))
        let eq = Hotkeys.carbon(Chord.parse("ctrl+cmd+=")!)
        #expect(eq.code == UInt32(kVK_ANSI_Equal) && eq.modifiers == UInt32(controlKey | cmdKey))
        #expect(Hotkeys.carbon(Chord.parse("cmd+s")!).code == UInt32(kVK_ANSI_S))
        #expect(Hotkeys.carbon(Chord.parse("cmd+-")!).code == UInt32(kVK_ANSI_Minus))
        #expect(Hotkeys.carbon(Chord.parse("cmd+f20")!).code == UInt32(kVK_F20))
    }

    /// Every key `Chord.parse` accepts has its own code.
    @Test func everyParsedKeyHasADistinctCode() {
        let codes = Chord.keys.map { Hotkeys.carbon(Chord(modifiers: [.cmd], key: $0)).code }
        #expect(Set(codes).count == Chord.keys.count)
    }
}

@MainActor
@Suite struct CtlRouteTests {
    func call(_ app: App, _ name: String, _ body: String? = nil) -> (Int, String, () -> Void) {
        guard case let .complete(head, _) = HTTP.parseHead(Array("POST /ctl/\(name) HTTP/1.1\r\n\r\n".utf8)) else { fatalError() }
        let (reply, after) = app.respond(head, .ctl(name), body.map { Array($0.utf8) })
        let text = String(decoding: reply, as: UTF8.self)
        let status = Int(text.split(separator: " ")[1])!
        return (status, String(text.split(separator: "\r\n\r\n", omittingEmptySubsequences: false).last ?? ""), after)
    }

    @Test func everyVerbAnswersWithItsSentence() {
        let (a, _) = Shell.app()
        for name in ["hush", "stop", "back", "skip", "replay", "jump", "decision", "where", "faster", "slower", "mode"] {
            let (status, body, _) = call(a, name)
            #expect(status == 200, "\(name)")
            #expect(body.hasPrefix("{\"said\":\"") && !body.contains("\"said\":\"\""), "\(name): \(body)")
        }
        #expect(call(Shell.app().0, "where").1 == "{\"said\":\"No sessions.\"}")
    }

    @Test func rateAndModeTakeAValueAndPersist() throws {
        let (a, paths) = Shell.app()
        let (status, body, after) = call(a, "rate", "{\"value\": 250}")
        #expect(status == 200 && body == "{\"said\":\"250.\"}")
        after()
        let (_, modeBody, modeAfter) = call(a, "mode", "{\"value\":\"alerts\"}")
        #expect(modeBody == "{\"said\":\"Alerts.\"}")
        modeAfter()
        let saved = Config.decode(try #require(Files.read(paths.config)))
        #expect(saved.rate == 250 && saved.mode == .alerts)
        #expect(call(a, "rate", "{\"value\":\"300\"}").1 == "{\"said\":\"300.\"}", "a numeric string works too")
    }

    @Test func badValuesAndUnknownRoutesAreRefused() {
        let (a, _) = Shell.app()
        #expect(call(a, "rate").0 == 400)
        #expect(call(a, "rate", "{\"value\":\"fast\"}").0 == 400)
        #expect(call(a, "mode", "{\"value\":\"loud\"}").0 == 400)
        #expect(call(a, "nope").0 == 404)
    }
}

@MainActor
@Suite struct KeepAliveTests {
    /// The real engine plays silence while on and stops when off; a cold start
    /// holds back what follows for the warm-up.
    @Test func engineRunsWhileOnAndColdStartWaits() async throws {
        let k = KeepAlive(recording: false)
        #expect(!k.warming)
        k.set(true)
        #expect(k.warming)
        let t0 = Date()
        await withCheckedContinuation { (c: CheckedContinuation<Void, Never>) in k.afterWarm { c.resume() } }
        #expect(Date().timeIntervalSince(t0) >= KeepAlive.warmUp - 0.05)
        #expect(!k.warming)
        #expect(k.isPlaying)
        k.set(false)
        #expect(!k.isPlaying && !k.warming)
    }

    /// A stop clears the player's buffers: every start must loop its own silence.
    @Test func everyStartLoopsSilence() async throws {
        let k = KeepAlive(recording: false)
        k.set(true); k.set(false)
        k.set(true); k.set(false)
        try await Task.sleep(for: .milliseconds(300))
        #expect(k.loopsEnded == 2)
    }

    @Test func recordingTouchesNoAudio() {
        let k = KeepAlive(recording: true)
        k.set(true)
        #expect(k.warming && !k.isPlaying)
    }
}

@MainActor
@Suite struct EffectOrderTests {
    /// While a cold keep-alive warms up, later batches wait behind the held one,
    /// and speech a later input cut is never played.
    @Test func coldStartHoldsLaterBatchesAndDropsCutSpeech() async throws {
        let (a, _) = Shell.app()
        a.send(.boot(plan: VoiceResolver.plan(for: nil, voices: []), startTier: nil, speak: false))
        a.send(.agent(Event(session: "A", label: "web",
                            kind: .prose(text: "Hello there.\n", turn: "t1", message: "m1", index: 0, final: true))))
        a.send(.control(.hush))
        let said = { a.engines.values.flatMap { ($0 as! RecorderEngine).said } }
        #expect(said().isEmpty, "nothing plays into a cold output")
        try await Task.sleep(for: .milliseconds(KeepAlive.warmUp * 1000 + 300))
        #expect(said() == ["Stopped."])
    }
}
