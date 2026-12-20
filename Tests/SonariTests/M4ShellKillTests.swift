// Tests that kill the survivors of the M4 hand mutation pass in the shell.
// Every home is a fresh temp dir; the real launchctl is never asked to change a thing.

import Darwin
import Foundation
import Testing
import SonariCore
@testable import sonari

/// A list several threads append to.
final class Log4: @unchecked Sendable {
    private let lock = NSLock()
    private var all: [String] = []
    func add(_ s: String) { lock.lock(); all.append(s); lock.unlock() }
    var list: [String] { lock.lock(); defer { lock.unlock() }; return all }
}

/// A loopback listener that is not served: connects complete in the kernel
/// (up to the backlog) and nothing ever answers. Its fd and port.
func quietListener(backlog: Int32 = 8) -> (fd: Int32, port: Int) {
    let l = socket(AF_INET, SOCK_STREAM, 0)
    var a = sockaddr_in(); a.sin_family = sa_family_t(AF_INET); a.sin_addr.s_addr = inet_addr("127.0.0.1")
    _ = withUnsafePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(l, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }
    listen(l, backlog)
    var len = socklen_t(MemoryLayout<sockaddr_in>.size)
    _ = withUnsafeMutablePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { getsockname(l, $0, &len) } }
    return (l, Int(UInt16(bigEndian: a.sin_port)))
}

/// True when a connection is waiting to be accepted on `listener`.
func hasPendingConnection(_ listener: Int32) -> Bool {
    _ = fcntl(listener, F_SETFL, fcntl(listener, F_GETFL) | O_NONBLOCK)
    let c = accept(listener, nil, nil)
    if c >= 0 { close(c) }
    return c >= 0
}

private let ok = "HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"

/// The failure of a call, nil when it succeeded.
func failure(_ r: Result<Client.Response, Client.Failure>) -> Client.Failure? {
    if case let .failure(f) = r { return f }
    return nil
}

@Suite struct M4ClientKillTests {
    func home(token: String? = "tok") -> Paths {
        let p = Temp.home()
        if let token { try! Files.write(Data(token.utf8), to: p.token, mode: 0o600) }
        return p
    }

    /// A shadow app's port first, then the real one; a missing or garbled marker leaves the real one.
    @Test func theShadowPortComesBeforeTheRealOne() throws {
        let p = home()
        #expect(Client.ports(p) == [Identity.port])
        try Files.write(Data("51234".utf8), to: p.shadowMarker)
        #expect(Client.ports(p) == [51234, Identity.port])
        try Files.write(Data("garbage".utf8), to: p.shadowMarker)
        #expect(Client.ports(p) == [Identity.port])
        #expect(Client.shadowPort(p) == nil)
    }

    /// An explicit port list replaces the marker's.
    @Test func thePortsOverrideReplacesTheMarkersPort() throws {
        let live = ClientDeadlineTests.server([(0, ok)], hold: 0.3)
        let p = home()
        try Files.write(Data("\(live)".utf8), to: p.shadowMarker)
        let r = Client.call(p, "GET", "/health", nil, timeout: 0.5, ports: [PingRunnerTests.closedPort()], needsToken: false)
        #expect(failure(r) == .down, "\(r)")
        // Without the override the marker's port is asked, and answers.
        guard case .success = Client.call(p, "GET", "/health", nil, timeout: 1, needsToken: false) else { Issue.record("marker port not asked"); return }
    }

    /// A port that is down passes the call on to the next; the first answer is returned.
    @Test func aDownPortFallsThroughToTheNext() {
        let live = ClientDeadlineTests.server([(0, ok)], hold: 0.3)
        let r = Client.call(home(), "GET", "/health", nil, timeout: 1, ports: [PingRunnerTests.closedPort(), live], needsToken: false)
        guard case let .success(resp) = r else { Issue.record("\(r)"); return }
        #expect(resp.status == 200)
        // Every port down: down.
        let none = Client.call(home(), "GET", "/health", nil, timeout: 0.5,
                               ports: [PingRunnerTests.closedPort(), PingRunnerTests.closedPort()], needsToken: false)
        #expect(failure(none) == .down)
    }

    /// A port that takes the connection and never answers is silent, not down.
    @Test func aConnectionWithNoReplyIsSilent() {
        let (l, port) = quietListener()
        defer { close(l) }
        #expect(failure(Client.call(home(), port, "GET", "/health", nil, timeout: 0.2, needsToken: false)) == .silent)
    }

    /// A silent port, like a down one, passes the call on to the next.
    @Test func aSilentPortFallsThroughToTheNext() {
        let (l, quiet) = quietListener()
        defer { close(l) }
        let live = ClientDeadlineTests.server([(0, ok)], hold: 0.5)
        let r = Client.call(home(), "GET", "/health", nil, timeout: 0.3, ports: [quiet, live], needsToken: false)
        guard case let .success(resp) = r else { Issue.record("\(r)"); return }
        #expect(resp.status == 200)
    }

    /// An answer that is not "down" stops the walk: the next port is not asked.
    @Test func aReplyOtherThanDownIsNotWalkedPast() {
        let first = ClientDeadlineTests.server([(0, "HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")], hold: 0.3)
        let (second, secondPort) = quietListener()
        defer { close(second) }
        let r = Client.call(home(), "GET", "/health", nil, timeout: 1, ports: [first, secondPort], needsToken: false)
        guard case let .success(resp) = r else { Issue.record("\(r)"); return }
        #expect(resp.status == 403)
        #expect(!hasPendingConnection(second))
    }

    /// With a token required and none on disk the call fails at once and never connects.
    @Test func noTokenMeansNoConnection() {
        let (l, port) = quietListener()
        defer { close(l) }
        let missing = Client.call(home(token: nil), "POST", "/say", ["text": "x"], timeout: 0.3, ports: [port])
        #expect(failure(missing) == .noToken)
        let empty = Client.call(home(token: ""), "POST", "/say", ["text": "x"], timeout: 0.3, ports: [port])
        #expect(failure(empty) == .noToken)
        #expect(!hasPendingConnection(l), "the call reached the app without a token")
        // A probe that needs none does connect.
        _ = Client.call(home(token: nil), "GET", "/health", nil, timeout: 0.2, ports: [port], needsToken: false)
        #expect(hasPendingConnection(l))
    }

    @Test func aRefusedConnectIsTheSandboxAndAnyOtherIsDown() {
        #expect(Client.failure(connectErrno: EPERM) == .sandboxed)
        for e in [ECONNREFUSED, ETIMEDOUT, EHOSTUNREACH, 0] { #expect(Client.failure(connectErrno: e) == .down, "\(e)") }
    }

    /// The deadline for a caller that names none is 3 s (a test of it would take 3 s).
    @Test func theDefaultDeadlineIsThreeSeconds() {
        #expect(Client.defaultTimeout == 3)
    }

    /// A listener whose backlog is full leaves a connect pending: the call is cut at its deadline.
    @Test func aConnectThatNeverCompletesIsCutAtTheDeadline() {
        let (l, port) = quietListener(backlog: 1)
        defer { close(l) }
        // Fill the queue with connects that stay pending.
        var fillers: [Int32] = []
        defer { fillers.forEach { close($0) } }
        var stuck = false
        for _ in 0..<64 where !stuck {
            let fd = socket(AF_INET, SOCK_STREAM, 0)
            _ = fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK)
            var a = sockaddr_in(); a.sin_family = sa_family_t(AF_INET); a.sin_addr.s_addr = inet_addr("127.0.0.1")
            a.sin_port = in_port_t(UInt16(port).bigEndian)
            _ = withUnsafePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { connect(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }
            var p = pollfd(fd: fd, events: Int16(POLLOUT), revents: 0)
            stuck = poll(&p, 1, 150) == 0
            fillers.append(fd)
        }
        guard stuck else { Issue.record("this machine's backlog never filled"); return }
        let done = DispatchSemaphore(value: 0)
        let result = Log4()
        let t = Date()
        let tmp = home()
        DispatchQueue.global().async {
            result.add("\(String(describing: failure(Client.call(tmp, "GET", "/health", nil, timeout: 0.3, ports: [port], needsToken: false))))")
            done.signal()
        }
        let finished = done.wait(timeout: .now() + 1.5) == .success
        #expect(finished && Date().timeIntervalSince(t) < 0.8, "the connect outlived its 0.3 s deadline")
        #expect(result.list == ["Optional(sonari.Client.Failure.down)"], "\(result.list)")
    }

    /// A reply that trickles in never completes: the call ends at its deadline, not the trickle's.
    @Test func aTricklingReplyIsCutAtTheDeadline() {
        let (l, port) = quietListener()
        Thread.detachNewThread {
            let c = accept(l, nil, nil)
            var one: Int32 = 1
            setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &one, socklen_t(MemoryLayout<Int32>.size))
            for _ in 0..<12 { Thread.sleep(forTimeInterval: 0.2); _ = Darwin.send(c, "x", 1, 0) }
            close(c); close(l)
        }
        let t = Date()
        let r = Client.call(home(), "GET", "/health", nil, timeout: 0.5, ports: [port], needsToken: false)
        guard case .failure = r else { Issue.record("\(r)"); return }
        #expect(Date().timeIntervalSince(t) < 0.9)
    }
}

@Suite struct M4PingKillTests {
    func home(token: String = "file-token") -> Paths {
        let p = Temp.home()
        try! Files.write(Data(token.utf8), to: p.token, mode: 0o600)
        return p
    }

    /// Through the app it stamps too: the same line inside ten minutes stays silent.
    @Test func aLineThroughTheAppStampsAndThrottles() {
        let p = home(), s = PingRunnerTests.Sounds()
        PingRunner.run(paths: p, envToken: nil, health: .up, shadow: false, sinks: s.sinks)
        #expect(s.viaApp == ["Sonari token missing"])
        #expect((Files.readStamp(p.deadmanStamp("Sonari token missing"))?.age ?? 99) < 5)
        PingRunner.run(paths: p, envToken: nil, health: .up, shadow: false, sinks: s.sinks)
        #expect(s.viaApp == ["Sonari token missing"] && s.detached.isEmpty && s.printed.isEmpty)
    }

    /// An app that takes the connection and never answers holds the hook for half a second, not longer.
    @Test func theLineToTheAppWaitsHalfASecond() {
        let (l, port) = quietListener()
        defer { close(l) }
        let sinks = PingRunner.sinks(paths: home(), port: port)
        let t = Date()
        #expect(!sinks.viaApp("Sonari token missing"))
        let took = Date().timeIntervalSince(t)
        #expect(took >= 0.4 && took < 1.0, "took \(took)")
        #expect(PingRunner.sayTimeout == 0.5)
    }

    /// The line reaches the app's /say as JSON.
    @Test func theLineToTheAppIsAPostToSay() {
        let (l, port) = quietListener()
        defer { close(l) }
        _ = PingRunner.sinks(paths: home(), port: port).viaApp("Sonari is down")
        var ready = pollfd(fd: l, events: Int16(POLLIN), revents: 0)
        guard poll(&ready, 1, 1000) == 1 else { Issue.record("the line never reached the listener"); return }
        let c = accept(l, nil, nil)
        defer { close(c) }
        var buf = [UInt8](repeating: 0, count: 4096)
        let n = recv(c, &buf, buf.count, MSG_DONTWAIT)
        let request = String(decoding: buf[0..<max(0, n)], as: UTF8.self)
        #expect(request.hasPrefix("POST /say HTTP/1.1") && request.contains("X-Sonari-Token: file-token") && request.hasSuffix("{\"text\":\"Sonari is down\"}"), "\(request)")
    }
}

@Suite struct M4DoorKillTests {
    @Test func aRefusalIsNeverASuccessStatus() {
        #expect(SystemLaunchctl.refused != 0)
    }

    /// A refused bootstrap is an install failure, not a quiet success; a refused bootout is "not loaded".
    @Test func aRefusingDoorFailsTheInstall() {
        let p = Temp.home()
        let door = SystemLaunchctl(realHome: false)
        #expect(throws: Installer.Failure.self) {
            try Installer.install(paths: p, binary: Temp.binary(p), realHome: true, uid: 99999, launchctl: door, retryDelay: 0)
        }
    }

    /// Only the account's own HOME gets a door that can change anything.
    @Test func theDoorIsRealOnlyForThePasswdHome() {
        #expect(SystemLaunchctl.forAccount(home: "/tmp/sacrificial", passwdHome: "/Users/someone").realHome == false)
        #expect(SystemLaunchctl.forAccount(home: "/Users/someone", passwdHome: "/Users/someone").realHome == true)
        #expect(SystemLaunchctl.forAccount(home: "/Users/someone/", passwdHome: "/Users/someone").realHome == true)
        #expect(SystemLaunchctl.forAccount(home: "/Users/someone", passwdHome: nil).realHome == false)
        #expect(SystemLaunchctl.forAccount(home: NSTemporaryDirectory() + "x").realHome == false)
    }
}

@Suite struct M4InstallerKillTests {
    @Test func theNextStepsNameTheInstalledCommand() throws {
        let p = Temp.home()
        let out = try Installer.install(paths: p, binary: Temp.binary(p), realHome: false, uid: 501, launchctl: FakeLaunchctl()).joined(separator: "\n")
        #expect(out.contains("  2. sonari hooks "))
        #expect(out.contains("  3. sonari doctor "))
    }

    /// The installed copy installing itself says nothing was written to the binary.
    @Test func theInstalledCopyReportsNoWriteOfItself() throws {
        let p = Temp.home()
        let lc = FakeLaunchctl()
        let first = try Installer.install(paths: p, binary: Temp.binary(p), realHome: false, uid: 501, launchctl: lc)
        #expect(first.contains("wrote \(p.binary)"))
        let again = try Installer.install(paths: p, binary: p.binary, realHome: false, uid: 501, launchctl: lc)
        #expect(!again.contains("wrote \(p.binary)"))
    }
}

@Suite struct M4AlarmKillTests {
    /// The alarm's script against stub `afplay` and `say`; the stubs' calls in order.
    func calls(sound: String, voice: String? = nil) throws -> [String] {
        let dir = NSTemporaryDirectory() + "sonari-alarm4-\(UUID().uuidString)"
        try FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        let log = dir + "/calls"
        for name in ["afplay", "say"] {
            try Files.write(Data("#!/bin/sh\necho \"\(name) $*\" >> \(log)\n".utf8), to: dir + "/" + name, mode: 0o755)
        }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sh")
        p.arguments = Detached.alarmArgs("Sonari is down", config: Config(voice: voice, earcons: ["failure": sound]),
                                         say: dir + "/say", afplay: dir + "/afplay")
        try p.run()
        p.waitUntilExit()
        return (Files.read(log).map { String(decoding: $0, as: UTF8.self) } ?? "").split(separator: "\n").map(String.init)
    }

    /// The earcon plays when its file exists, and only then; the line is said either way.
    @Test func theEarconPlaysOnlyWhenItsFileExists() throws {
        try #require(FileManager.default.fileExists(atPath: "/System/Library/Sounds/Sosumi.aiff"))
        #expect(try calls(sound: "Sosumi") == ["afplay /System/Library/Sounds/Sosumi.aiff", "say -- Sonari is down"])
        #expect(try calls(sound: "") == ["say -- Sonari is down"])
        #expect(try calls(sound: "NoSuchSoundHere") == ["say -- Sonari is down"])
        #expect(try calls(sound: "Sosumi", voice: "Test Voice") == ["afplay /System/Library/Sounds/Sosumi.aiff", "say -v Test Voice -- Sonari is down"])
    }
}

@Suite struct M4WatchdogShellKillTests {
    @Test func theTimerStartsAtTheSpecInterval() {
        let d = HangWatchdog(hop: { _ in }, onHang: {})
        #expect(d.every == nil)
        d.start()
        #expect(d.every == Watchdog.interval && d.every == 5)
    }

    /// An idle app has no timer: it exists only once started and while armed.
    @Test func theTimerExistsOnlyWhileStartedAndArmed() {
        let d = HangWatchdog(hop: { _ in }, onHang: {})
        d.arm(true)
        #expect(!d.isTicking, "armed before start: no timer")
        d.arm(false)
        d.start()
        #expect(!d.isTicking, "started, unarmed: no timer")
        d.arm(true)
        #expect(d.isTicking)
        d.arm(true)
        #expect(d.isTicking)
        d.arm(false)
        #expect(!d.isTicking, "disarmed: the timer is gone")
    }

    @Test func armingIsReadBack() {
        let d = HangWatchdog(hop: { _ in }, onHang: {})
        #expect(!d.isArmed)
        d.arm(true)
        #expect(d.isArmed)
        d.arm(false)
        #expect(!d.isArmed)
    }
}

@MainActor
@Suite(.serialized) struct M4AppKillTests {
    /// Only a numbered session arms the watchdog; the direct session, none and a closed one do not.
    @Test func onlyANumberedSessionArmsTheWatchdog() async {
        let (a, _) = Shell.app()
        _ = await Shell.capture { _ in a.boot() }
        #expect(!a.watchdog.isArmed)
        a.send(.agent(.direct("Hello there.")))
        #expect(a.state.sessions.values.contains { $0.number == nil } && !a.watchdog.isArmed, "the direct session is not live")
        a.send(.agent(Event(session: "A", label: "web", kind: .status(.turnStart))))
        #expect(a.state.sessions.values.contains { $0.number != nil } && a.watchdog.isArmed)
        a.send(.agent(Event(session: "A", label: "web", kind: .status(.ended))))
        #expect(!a.state.sessions.values.contains { $0.number != nil })
        #expect(!a.watchdog.isArmed, "no live session left")
    }

    /// A hang sounds the failure earcon (a shadow run stays silent), then aborts.
    @Test func aHangSoundsThenAborts() async {
        for shadow in [false, true] {
            let log = Log4()
            let config = Config(earcons: ["failure": "Basso"])
            let hang = App.onHang(shadow: shadow, config: config,
                                  earcon: { log.add("earcon \($0.earcons["failure"] ?? "")") }, abort: { log.add("abort") })
            let lines = await Shell.capture { _ in hang() }
            #expect(log.list == (shadow ? ["abort"] : ["earcon Basso", "abort"]), "shadow \(shadow)")
            #expect(lines.sink("watchdog").map { $0["hung"] as? Bool } == [true])
        }
    }
}

/// Review findings on `sonari ping`, each pinned before its fix. Every env is an
/// explicit dictionary: this process's own may carry the very variables tested.
@Suite struct PingReviewTests {
    func home(token: String = "file-token") -> Paths {
        let p = Temp.home()
        try! Files.write(Data(token.utf8), to: p.token, mode: 0o600)
        return p
    }

    /// Runs `execute` with a probe that hears `heard`; what sounded, and whether the probe was asked.
    func execute(_ env: [String: String], heard: PingProbe) -> (sounds: PingRunnerTests.Sounds, probed: Bool, paths: Paths) {
        let p = home(), s = PingRunnerTests.Sounds()
        var probed = false
        PingRunner.execute(p, env: env, probe: { _ in probed = true; return heard }, sinks: { _ in s.sinks })
        return (s, probed, p)
    }

    /// The sandbox marker alone does not silence the dead-man: whether Claude Code
    /// sets it in hook commands is unknown, and if it did, a guard on it would mute
    /// every sandboxed session. Only a connect the sandbox refused is silent.
    @Test func theSandboxMarkerAloneDoesNotSilence() {
        let r = execute(["SANDBOX_RUNTIME": "1"], heard: .down)
        #expect(r.probed)
        #expect(r.sounds.detached == ["Sonari is down"])
    }

    /// A connect the sandbox refused says nothing about the app: silent, no stamp.
    @Test func aSandboxRefusedProbeStaysSilent() {
        let r = execute([:], heard: .sandboxed)
        #expect(r.sounds.detached.isEmpty && r.sounds.viaApp.isEmpty && r.sounds.printed.isEmpty)
        #expect(PingRunnerTests.stamps(r.paths).isEmpty)
    }

    /// Outside the sandbox down sounds, whatever the child marker: Claude Code
    /// sets `CLAUDE_CODE_CHILD_SESSION=1` in every hook command it spawns, so a
    /// guard on it would mute the dead-man in every session.
    @Test func otherwiseDownSounds() {
        for env in [[:], ["CLAUDE_CODE_CHILD_SESSION": "1"], ["CLAUDE_CODE_CHILD_SESSION": ""], ["CLAUDE_CODE_CHILD_SESSION": "0"]] {
            let r = execute(env, heard: .down)
            #expect(r.probed, "\(env)")
            #expect(r.sounds.detached == ["Sonari is down"], "\(env)")
        }
    }

    /// The probe maps a sandbox-refused connect, on either port, to sandboxed.
    @Test func aSandboxRefusedConnectIsSandboxedNotDown() {
        let p = home()
        #expect(PingRunner.probe(p, realPort: 1, ask: { _ in .failure(.sandboxed) }) == .sandboxed)
        try! Files.write(Data("2".utf8), to: p.shadowMarker)
        #expect(PingRunner.probe(p, realPort: 1, ask: { _ in .failure(.sandboxed) }) == .sandboxed)
        #expect(PingRunner.probe(p, realPort: 1, ask: { _ in .failure(.down) }) == .down)
    }

    /// The line is stamped only once the app took it; a refused line falls
    /// back to the detached alarm, which stamps.
    @Test func theAppLineStampsOnlyOnceTaken() {
        let p = home(), s = PingRunnerTests.Sounds()
        let stamp = p.deadmanStamp("Sonari token missing")
        s.onViaApp = { #expect(!Temp.exists(stamp), "stamped before the app answered") }
        PingRunner.run(paths: p, envToken: nil, health: .up, shadow: false, sinks: s.sinks)
        #expect(s.viaApp == ["Sonari token missing"] && s.detached.isEmpty && Temp.exists(stamp))
    }

    @Test func aLineTheAppRefusesSoundsDetachedAndStamps() {
        let p = home(), s = PingRunnerTests.Sounds()
        s.appTakes = false
        PingRunner.run(paths: p, envToken: nil, health: .up, shadow: false, sinks: s.sinks)
        #expect(s.viaApp == ["Sonari token missing"] && s.detached == ["Sonari token missing"])
        #expect((Files.readStamp(p.deadmanStamp("Sonari token missing"))?.age ?? 99) < 5)
    }

    /// The line goes to the port the probe found the app on, never to a stale
    /// marker's port first; only a 2xx counts as taken.
    @Test func theLineGoesToTheAnsweringPortAndOnlyA2xxCounts() throws {
        let p = home()
        let (stale, stalePort) = quietListener()
        defer { close(stale) }
        try Files.write(Data("\(stalePort)".utf8), to: p.shadowMarker)
        let taken = ClientDeadlineTests.server([(0, "HTTP/1.1 202 Accepted\r\nContent-Length: 0\r\n\r\n")], hold: 0.5)
        #expect(PingRunner.sinks(paths: p, port: taken).viaApp("Sonari token missing"))
        #expect(!hasPendingConnection(stale), "the stale marker's port was asked")
        for status in ["403 Forbidden", "500 Internal Server Error"] {
            let port = ClientDeadlineTests.server([(0, "HTTP/1.1 \(status)\r\nContent-Length: 0\r\n\r\n")], hold: 0.5)
            #expect(!PingRunner.sinks(paths: p, port: port).viaApp("Sonari token missing"), "\(status)")
        }
        #expect(!PingRunner.sinks(paths: p, port: nil).viaApp("Sonari token missing"))
    }

    /// `execute` hands the sinks the port the probe heard the app on.
    @Test func executeHandsTheSinksTheAnsweringPort() {
        let p = home(), s = PingRunnerTests.Sounds()
        var given: [Int?] = []
        PingRunner.execute(p, env: [:], probe: { _ in .up(port: 4242, shadow: false) }, sinks: { given.append($0); return s.sinks })
        PingRunner.execute(p, env: [:], probe: { _ in .down }, sinks: { given.append($0); return s.sinks })
        #expect(given == [4242, nil])
    }

    /// A token line said a minute ago never mutes "Sonari is down".
    @Test func aTokenLineNeverMutesDown() {
        let p = home(), s = PingRunnerTests.Sounds()
        PingRunner.run(paths: p, envToken: nil, health: .up, shadow: false, sinks: s.sinks)
        PingRunner.run(paths: p, envToken: "old", health: .up, shadow: false, sinks: s.sinks)
        PingRunner.run(paths: p, envToken: "file-token", health: .down, shadow: false, sinks: s.sinks)
        #expect(s.viaApp == ["Sonari token missing", "Sonari token is stale. Restart Claude."])
        #expect(s.detached == ["Sonari is down"])
    }

    /// Lines that alternate (two sessions, or an app that flaps) each sound once per ten minutes.
    @Test func alternatingLinesEachSoundOnce() {
        let p = home(), s = PingRunnerTests.Sounds()
        for env in [nil, "old", nil, "old"] as [String?] {
            PingRunner.run(paths: p, envToken: env, health: .up, shadow: false, sinks: s.sinks)
        }
        for _ in 0..<2 {
            PingRunner.run(paths: p, envToken: "file-token", health: .down, shadow: false, sinks: s.sinks)
            PingRunner.run(paths: p, envToken: nil, health: .up, shadow: false, sinks: s.sinks)
        }
        #expect(s.viaApp == ["Sonari token missing", "Sonari token is stale. Restart Claude."])
        #expect(s.detached == ["Sonari is down"])
    }
}
