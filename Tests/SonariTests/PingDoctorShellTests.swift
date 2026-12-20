// M4 shell: the dead-man ping, detached sound, and doctor's facts.

import Darwin
import Foundation
import Testing
import SonariCore
@testable import sonari

@Suite struct PingRunnerTests {
    final class Sounds: @unchecked Sendable {
        var viaApp: [String] = [], detached: [String] = [], printed: [String] = []
        /// Whether the app takes a line (its /say answered 2xx).
        var appTakes = true
        /// Runs inside `viaApp`, before it answers.
        var onViaApp: () -> Void = {}
        var sinks: PingSinks {
            PingSinks(viaApp: { self.onViaApp(); self.viaApp.append($0); return self.appTakes },
                      detached: { self.detached.append($0) }, printLine: { self.printed.append($0) })
        }
    }

    func home(token: String = "tok", shadow: Bool = false) -> Paths {
        let p = Temp.home()
        try! Files.write(Data(token.utf8), to: p.token, mode: 0o600)
        if shadow { try! Files.write(Data("1".utf8), to: p.shadowMarker) }
        return p
    }

    @Test func downSoundsDetachedAndIsThrottledByItsStamp() {
        let p = home(), s = Sounds()
        PingRunner.run(paths: p, envToken: "tok", health: .down, shadow: false, sinks: s.sinks)
        PingRunner.run(paths: p, envToken: "tok", health: .down, shadow: false, sinks: s.sinks)
        #expect(s.detached == ["Sonari is down"] && s.viaApp.isEmpty && s.printed.isEmpty)
        #expect((Files.readStamp(p.deadmanStamp)?.age ?? 99) < 5)
    }

    @Test func downAfterTheThrottleSoundsAgain() throws {
        let p = home(), s = Sounds()
        try Files.write(Data("\(Date().timeIntervalSince1970 - 601) ".utf8), to: p.deadmanStamp)
        PingRunner.run(paths: p, envToken: "tok", health: .down, shadow: false, sinks: s.sinks)
        #expect(s.detached == ["Sonari is down"])
    }

    /// A shadow app answered: its lines print, never sound, never stamp.
    @Test func aShadowRunPrintsAndNeverSoundsOrStamps() {
        let p = home(shadow: true), s = Sounds()
        PingRunner.run(paths: p, envToken: nil, health: .up, shadow: true, sinks: s.sinks)
        PingRunner.run(paths: p, envToken: nil, health: .up, shadow: true, sinks: s.sinks)
        #expect(s.printed == ["Sonari token missing", "Sonari token missing"] && s.detached.isEmpty && s.viaApp.isEmpty)
        #expect(Self.stamps(p).isEmpty, "\(Self.stamps(p))")
    }

    /// The marker file alone does not make a shadow run: a stale one left by a
    /// killed shadow app must not mute the dead-man for the real app.
    @Test func aStaleMarkerDoesNotMuteTheDeadMan() {
        let p = home(shadow: true), s = Sounds()
        PingRunner.run(paths: p, envToken: "tok", health: .down, shadow: false, sinks: s.sinks)
        #expect(s.detached == ["Sonari is down"] && s.printed.isEmpty)
    }

    @Test func aMissingOrStaleTokenGoesThroughTheApp() {
        let p = home(token: "file-token"), s = Sounds()
        PingRunner.run(paths: p, envToken: nil, health: .up, shadow: false, sinks: s.sinks)
        #expect(s.viaApp == ["Sonari token missing"] && s.detached.isEmpty)
        try? FileManager.default.removeItem(atPath: p.deadmanStamp)
        PingRunner.run(paths: p, envToken: "old-token", health: .up, shadow: false, sinks: s.sinks)
        #expect(s.viaApp.last == "Sonari token is stale. Restart Claude.")
    }

    @Test func aHealthyAppWithTheRightTokenIsSilent() {
        let p = home(token: "file-token"), s = Sounds()
        PingRunner.run(paths: p, envToken: "file-token", health: .up, shadow: false, sinks: s.sinks)
        #expect(s.viaApp.isEmpty && s.detached.isEmpty && s.printed.isEmpty && Self.stamps(p).isEmpty)
    }

    /// Every dead-man stamp in the app dir, whichever line wrote it.
    static func stamps(_ p: Paths) -> [String] {
        ((try? FileManager.default.contentsOfDirectory(atPath: p.appDir)) ?? []).filter { $0.hasPrefix("deadman") }
    }

    /// A loopback port nobody listens on.
    static func closedPort() -> Int {
        let l = socket(AF_INET, SOCK_STREAM, 0)
        var a = sockaddr_in(); a.sin_family = sa_family_t(AF_INET); a.sin_addr.s_addr = inet_addr("127.0.0.1")
        _ = withUnsafePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(l, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }
        var len = socklen_t(MemoryLayout<sockaddr_in>.size)
        _ = withUnsafeMutablePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { getsockname(l, $0, &len) } }
        close(l)
        return Int(UInt16(bigEndian: a.sin_port))
    }

    /// A listener that answers any request; its port.
    @MainActor
    static func answering() async throws -> (Listener, Int) {
        let l = try Listener(port: 0, token: Array("ab".utf8)) { _, _, _ in (HTTP.response(200), {}) }
        let port = await withCheckedContinuation { (c: CheckedContinuation<Int, Never>) in
            l.start { r in if case let .success(p) = r { c.resume(returning: p) } else { c.resume(returning: -1) } }
        }
        return (l, port)
    }

    static func probe(_ p: Paths, realPort: Int) async -> PingProbe {
        await withCheckedContinuation { c in
            DispatchQueue.global().async { c.resume(returning: PingRunner.probe(p, realPort: realPort)) }
        }
    }

    /// A refused connect is down, fast, and with nothing answering it is no shadow run.
    @Test func probeFindsNothingOnAClosedPort() {
        let p = home()
        try! Files.write(Data("\(Self.closedPort())".utf8), to: p.shadowMarker)
        #expect(PingRunner.probe(p, realPort: Self.closedPort()) == .down)
    }

    /// A stale marker whose port is dead: the real port is asked, and its app counts.
    @MainActor
    @Test func aStaleMarkerFallsBackToTheRealPort() async throws {
        let (l, real) = try await Self.answering()
        let p = home()
        try Files.write(Data("\(Self.closedPort())".utf8), to: p.shadowMarker)
        #expect(await Self.probe(p, realPort: real) == .up(port: real, shadow: false))
        withExtendedLifetime(l) {}
    }

    /// A shadow marker whose port takes the connection and never answers is no
    /// shadow run (a reused port must not mute the dead-man), and the probe gives up within the budget.
    @Test func probeGivesUpOnASilentListener() {
        let p = home()
        let l = socket(AF_INET, SOCK_STREAM, 0)
        var a = sockaddr_in(); a.sin_family = sa_family_t(AF_INET); a.sin_addr.s_addr = inet_addr("127.0.0.1")
        _ = withUnsafePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(l, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }
        listen(l, 1)
        var len = socklen_t(MemoryLayout<sockaddr_in>.size)
        _ = withUnsafeMutablePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { getsockname(l, $0, &len) } }
        try! Files.write(Data("\(UInt16(bigEndian: a.sin_port))".utf8), to: p.shadowMarker)
        let t = Date()
        #expect(PingRunner.probe(p, realPort: Self.closedPort()) == .down)
        close(l)
        #expect(Date().timeIntervalSince(t) < 1.0)
    }

    /// The real app took the connection: it is alive, even with no reply in
    /// 300 ms (the hang watchdog covers a wedged app), so no "down" alarm.
    @Test func aConnectedRealAppIsUpWithoutAReply() {
        let (l, port) = quietListener()
        defer { close(l) }
        let t = Date()
        #expect(PingRunner.probe(home(), realPort: port) == .up(port: port, shadow: false))
        #expect(Date().timeIntervalSince(t) < 1.0)
    }

    /// A status line the deadline cut short is still the app talking: up.
    @Test func aCutReplyFromTheRealAppIsUp() {
        let port = ClientDeadlineTests.server([(0, "HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\nabc")], hold: 1)
        #expect(PingRunner.probe(home(), realPort: port) == .up(port: port, shadow: false))
    }

    /// Any reply from the shadow app is up and a shadow run: a 403 for a missing token file included.
    @MainActor
    @Test func anyReplyIsUpEvenWithNoTokenFile() async throws {
        let (l, port) = try await Self.answering()
        let p = Temp.home()  // no token file at all
        try Files.write(Data("\(port)".utf8), to: p.shadowMarker)
        #expect(await Self.probe(p, realPort: Self.closedPort()) == .up(port: port, shadow: true))
        withExtendedLifetime(l) {}
    }
}

@Suite struct DetachedTests {
    /// The child has /dev/null on all three and its own session.
    @Test func aDetachedChildHoldsNoPipeOfOurs() throws {
        let out = NSTemporaryDirectory() + "sonari-detached-\(UUID().uuidString)"
        // Its own session: it leads its process group.
        let script = "for i in 0 1 2; do [ /dev/fd/$i -ef /dev/null ] || exit 1; done; [ \"$(ps -o pgid= -p $$ | tr -d ' ')\" = \"$$\" ] || exit 2; echo ok > \"$1\""
        #expect(Detached.spawn("/bin/sh", ["-c", script, "sh", out]))
        var text = ""
        for _ in 0..<100 { if let d = Files.read(out) { text = String(decoding: d, as: UTF8.self); if text.hasSuffix("ok\n") { break } }; usleep(50_000) }
        #expect(text.hasSuffix("ok\n"), "stdio not on /dev/null or no session of its own: \(text)")
    }

    @Test func anUnrunnableProgramIsNotSpawned() {
        #expect(!Detached.spawn("/nonexistent/program", []))
    }

    @Test func theAlarmPlaysTheFailureSoundThenSaysTheLineInTheConfiguredVoice() {
        let args = Detached.alarmArgs("Sonari is down", config: Config(voice: "Test Voice"))
        #expect(args.dropFirst().first?.contains("[ -f \"$1\" ] && \"$5\" \"$1\"") == true && args.first == "-c")
        #expect(Array(args.dropFirst(3)) == ["/System/Library/Sounds/Sosumi.aiff", "/usr/bin/say", "Test Voice", "Sonari is down", "/usr/bin/afplay"])
        #expect(Array(Detached.alarmArgs("x", config: Config()).dropFirst(3)) == ["/System/Library/Sounds/Sosumi.aiff", "/usr/bin/say", "", "x", "/usr/bin/afplay"])
    }

    /// Runs the alarm's script in the foreground against a stub `say` that logs
    /// its arguments and refuses `-v` when `refuseVoice`; the stub's calls.
    func sayCalls(voice: String?, refuseVoice: Bool) throws -> [String] {
        let dir = NSTemporaryDirectory() + "sonari-alarm-\(UUID().uuidString)"
        try FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        let log = dir + "/calls", say = dir + "/say"
        let refuse = refuseVoice ? "[ \"$1\" = -v ] && { echo \"Voice not found.\" >&2; exit 1; }" : ""
        try Files.write(Data("#!/bin/sh\necho \"$*\" >> \(log)\n\(refuse)\nexit 0\n".utf8), to: say, mode: 0o755)
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sh")
        // No earcon: the stub is all that runs.
        p.arguments = Detached.alarmArgs("Sonari is down", config: Config(voice: voice, earcons: ["failure": ""]), say: say)
        try p.run()
        p.waitUntilExit()
        let text = Files.read(log).map { String(decoding: $0, as: UTF8.self) } ?? ""
        return text.split(separator: "\n").map(String.init)
    }

    /// A voice only the app's resolver knows makes `say -v` fail: the line is still said, in the default voice.
    @Test func aVoiceSayDoesNotKnowFallsBackToThePlainSay() throws {
        #expect(try sayCalls(voice: "Ava (Premium)", refuseVoice: true) == ["-v Ava (Premium) -- Sonari is down", "-- Sonari is down"])
    }

    @Test func aVoiceSayKnowsIsUsedOnce() throws {
        #expect(try sayCalls(voice: "Test Voice", refuseVoice: false) == ["-v Test Voice -- Sonari is down"])
        #expect(try sayCalls(voice: nil, refuseVoice: false) == ["-- Sonari is down"])
    }

    @Test func aSoundNameThatIsAPathIsNotPlayed() {
        #expect(Detached.failureSound(Config(earcons: ["failure": "../../evil"])) == "")
        #expect(Detached.failureSound(Config(earcons: ["failure": ""])) == "")
        #expect(Detached.failureSound(Config(earcons: ["failure": "Basso"])) == "/System/Library/Sounds/Basso.aiff")
    }
}

@Suite struct DoctorRunTests {
    @Test func sandboxIsTheEnvMarkerOrARefusedConnect() {
        #expect(DoctorRun.sandboxed(env: ["SANDBOX_RUNTIME": "1"], failure: nil))
        #expect(DoctorRun.sandboxed(env: [:], failure: .sandboxed))
        #expect(!DoctorRun.sandboxed(env: [:], failure: nil))
        #expect(!DoctorRun.sandboxed(env: [:], failure: .down))
    }

    @Test func factsReadSettingsUnderThatHomeAndAskLaunchctlReadOnly() throws {
        let p = Temp.home()
        let lc = FakeLaunchctl()
        let none = DoctorRun.facts(paths: p, status: nil, sandboxed: false, realHome: false, launchctl: lc, uid: 501)
        #expect(none.settings == nil && !none.oldSonariLoaded)
        #expect(lc.asked == ["gui/501/com.sonari.speechd", "gui/501/com.sonari.hotkeyd"] && lc.calls.isEmpty)

        let fixture = try Data(contentsOf: URL(fileURLWithPath: #filePath).deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("Fixtures/settings/complete.json"))
        try Files.write(fixture, to: p.home + "/.claude/settings.json")
        lc.loadedServices = ["gui/501/com.sonari.hotkeyd"]
        let facts = DoctorRun.facts(paths: p, status: nil, sandboxed: false, realHome: false, launchctl: lc, uid: 501)
        #expect(facts.settings == fixture && facts.oldSonariLoaded && !facts.sandboxed)
    }

    /// The login session's token is read (never set) only for the account's own HOME.
    @Test func theAppTokenIsAskedOnlyForTheRealHomeOutsideTheSandbox() throws {
        let p = Temp.home()
        try Files.write(Data("file-token".utf8), to: p.token)
        let lc = FakeLaunchctl()
        lc.env = ["SONARI_TOKEN": "file-token"]
        let real = DoctorRun.facts(paths: p, status: nil, sandboxed: false, realHome: true, launchctl: lc, uid: 501)
        #expect(real.appToken?.launchd == "file-token" && real.appToken?.file == "file-token")
        #expect(lc.asked.contains("getenv SONARI_TOKEN") && lc.calls.isEmpty)
        for (sandboxed, realHome) in [(false, false), (true, true)] {
            let quiet = FakeLaunchctl()
            let f = DoctorRun.facts(paths: p, status: nil, sandboxed: sandboxed, realHome: realHome, launchctl: quiet, uid: 501)
            #expect(f.appToken == nil && !quiet.asked.contains("getenv SONARI_TOKEN"))
        }
    }

    @Test func inTheSandboxLaunchctlIsNeverAsked() {
        let lc = FakeLaunchctl()
        lc.loadedServices = ["gui/501/com.sonari.speechd"]
        let facts = DoctorRun.facts(paths: Temp.home(), status: nil, sandboxed: true, realHome: true, launchctl: lc, uid: 501)
        #expect(lc.asked.isEmpty && !facts.oldSonariLoaded && facts.sandboxed)
    }

    @Test func theReportIsTheRowsThenTheVerdict() {
        let facts = DoctorFacts(status: nil, settings: nil, oldSonariLoaded: false, sandboxed: false)
        let report = DoctorRun.report(facts)
        #expect(report == Doctor.text(facts) + "\n\n" + Doctor.verdict(facts))
        #expect(report.hasSuffix("Sonari needs attention: app not reachable; no settings file."))
    }
}

@Suite struct ClientDeadlineTests {
    /// A raw loopback server: accepts one connection, sends `chunks` (each after
    /// its delay), then holds the socket open for `hold` seconds. Its port.
    static func server(_ chunks: [(after: Double, bytes: String)], hold: Double) -> Int {
        let l = socket(AF_INET, SOCK_STREAM, 0)
        var a = sockaddr_in(); a.sin_family = sa_family_t(AF_INET); a.sin_addr.s_addr = inet_addr("127.0.0.1")
        _ = withUnsafePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(l, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }
        listen(l, 1)
        var len = socklen_t(MemoryLayout<sockaddr_in>.size)
        _ = withUnsafeMutablePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { getsockname(l, $0, &len) } }
        Thread.detachNewThread {
            let c = accept(l, nil, nil)
            for chunk in chunks {
                Thread.sleep(forTimeInterval: chunk.after)
                _ = chunk.bytes.withCString { Darwin.send(c, $0, strlen($0), 0) }
            }
            Thread.sleep(forTimeInterval: hold)
            close(c); close(l)
        }
        return Int(UInt16(bigEndian: a.sin_port))
    }

    /// A reply the deadline cuts is a failure, not a success with half a body,
    /// and the call returns at the deadline, not a whole timeout later.
    @Test func aDeadlineMidReplyFailsOnTime() {
        let port = Self.server([(0.4, "HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\nabc")], hold: 2)
        let t = Date()
        let r = Client.call(Temp.home(), port, "GET", "/health", nil, timeout: 0.5, needsToken: false)
        let took = Date().timeIntervalSince(t)
        guard case .failure = r else { Issue.record("a cut reply succeeded: \(r)"); return }
        #expect(took < 0.75, "took \(took)")
    }

    /// A whole reply on a connection the server keeps open is complete by its Content-Length.
    @Test func aWholeReplyIsCompleteWithoutTheClose() {
        let port = Self.server([(0, "HTTP/1.1 200 OK\r\nContent-Length: 3\r\n\r\nabc")], hold: 1.5)
        let t = Date()
        let r = Client.call(Temp.home(), port, "GET", "/health", nil, timeout: 1, needsToken: false)
        guard case let .success(resp) = r else { Issue.record("\(r)"); return }
        #expect(resp.status == 200 && resp.body == Data("abc".utf8))
        #expect(Date().timeIntervalSince(t) < 0.5)
    }

    /// The socket timeout: whole seconds and a microsecond part below one second; never zero (no timeout).
    @Test func timeoutsAreValidTimevals() {
        let a = Client.socketTimeout(1.5)
        #expect(a.tv_sec == 1 && a.tv_usec == 500_000)
        for s in [0.9999999, 0.99999999999999989, 2.9999999999] {
            let t = Client.socketTimeout(s)
            #expect(t.tv_usec >= 0 && t.tv_usec < 1_000_000, "\(s): \(t)")
        }
        let z = Client.socketTimeout(0)
        #expect(z.tv_sec > 0 || z.tv_usec > 0)
        #expect(Client.socketTimeout(-1).tv_sec == 0 && Client.socketTimeout(-1).tv_usec > 0)
    }
}
