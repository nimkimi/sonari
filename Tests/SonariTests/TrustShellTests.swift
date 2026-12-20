// M4 shell: the hang watchdog, and the exit note and restart line in the app.

import Darwin
import Foundation
import Testing
import SonariCore
@testable import sonari

final class Clock: @unchecked Sendable {
    private let lock = NSLock()
    private var t = 100.0
    var now: Double { lock.lock(); defer { lock.unlock() }; return t }
    func advance(_ s: Double) { lock.lock(); t += s; lock.unlock() }
}

final class Hops: @unchecked Sendable {
    private let lock = NSLock()
    private var work: [@Sendable () -> Void] = []
    var count: Int { lock.lock(); defer { lock.unlock() }; return work.count }
    func add(_ w: @escaping @Sendable () -> Void) { lock.lock(); work.append(w); lock.unlock() }
    /// The executor answers.
    func run() { lock.lock(); let w = work; work = []; lock.unlock(); w.forEach { $0() } }
}

@Suite struct HangWatchdogTests {
    func dog(_ clock: Clock, _ hops: Hops, hung: @escaping @Sendable () -> Void) -> HangWatchdog {
        HangWatchdog(clock: { clock.now }, hop: { hops.add($0) }, onHang: hung)
    }

    @Test func unarmedNeverHopsOrHangs() {
        let (c, h) = (Clock(), Hops())
        let hung = HangFlag()
        let d = dog(c, h) { hung.set() }
        for _ in 0..<5 { c.advance(5); d.tick() }
        #expect(h.count == 0 && !hung.value)
    }

    @Test func anAnsweringExecutorNeverHangs() {
        let (c, h) = (Clock(), Hops())
        let hung = HangFlag()
        let d = dog(c, h) { hung.set() }
        d.arm(true)
        for _ in 0..<10 { c.advance(5); d.tick(); h.run() }
        #expect(!hung.value)
    }

    @Test func tenSecondsWithoutABeatIsAHangAndNotBefore() {
        let (c, h) = (Clock(), Hops())
        let hung = HangFlag()
        let d = dog(c, h) { hung.set() }
        d.arm(true)
        c.advance(5); d.tick()
        #expect(!hung.value && h.count == 1, "5 s: ask the executor, which never answers")
        c.advance(4.9); d.tick()
        #expect(!hung.value)
        c.advance(0.1); d.tick()
        #expect(hung.value)
    }

    @Test func aMacThatSleptIsNotHung() {
        let (c, h) = (Clock(), Hops())
        let hung = HangFlag()
        let d = dog(c, h) { hung.set() }
        d.arm(true)
        c.advance(5); d.tick(); h.run()
        c.advance(3600); d.tick()
        #expect(!hung.value)
    }

    @Test func theTimerFiresOnItsOwnQueueWhileArmedOnly() async throws {
        let h = Hops()
        let d = HangWatchdog(hop: { h.add($0) }, onHang: {})
        d.start(interval: 0.05)
        try await Task.sleep(for: .milliseconds(300))
        #expect(h.count == 0, "unarmed: no hops")
        d.arm(true)
        try await Task.sleep(for: .milliseconds(300))
        #expect(h.count >= 3)
        d.arm(false)
        let seen = h.count
        try await Task.sleep(for: .milliseconds(300))
        #expect(h.count == seen)
    }
}

final class HangFlag: @unchecked Sendable {
    private let lock = NSLock()
    private var v = false
    var value: Bool { lock.lock(); defer { lock.unlock() }; return v }
    func set() { lock.lock(); v = true; lock.unlock() }
}

@MainActor
@Suite(.serialized) struct RestartTests {
    func paths(_ a: App) -> Paths { a.paths }

    func queued(_ a: App) async -> [String] {
        _ = await Shell.eventually { Tier.allCases.contains { !(a.engines[$0] as! RecorderEngine).said.isEmpty } }
        return Tier.allCases.flatMap { (a.engines[$0] as! RecorderEngine).said }
    }

    func said(_ a: App, containing text: String) async -> Bool {
        await Shell.eventually { Tier.allCases.contains { (a.engines[$0] as! RecorderEngine).said.contains { $0.contains(text) } } }
    }

    @Test func aCleanExitNoteBecomesTheRestartLineAndIsConsumed() async throws {
        let (a, p) = Shell.app()
        try Files.write(ExitNote(unread: 3, sessions: 2).encode(), to: p.crashFiles(shadow: true).exitNote)
        _ = await Shell.capture { _ in a.boot() }
        let line = "Sonari restarted. Dropped 3 unread replies in 2 sessions; pending questions unknown until each session's next event."
        #expect(await said(a, containing: line))
        #expect(!Temp.exists(p.crashFiles(shadow: true).exitNote) && Temp.exists(p.crashFiles(shadow: true).runMarker))
    }

    @Test func aMarkerWithNoNoteIsACrash() async throws {
        let (a, p) = Shell.app()
        try Files.write(Data("123".utf8), to: p.crashFiles(shadow: true).runMarker)
        _ = await Shell.capture { _ in a.boot() }
        #expect(await said(a, containing: "Sonari restarted after a crash; anything unread is gone."))
    }

    @Test func aNoteWinsOverAMarker() async throws {
        let (a, p) = Shell.app()
        try Files.write(Data("123".utf8), to: p.crashFiles(shadow: true).runMarker)
        try Files.write(ExitNote(unread: 1, sessions: 1).encode(), to: p.crashFiles(shadow: true).exitNote)
        _ = await Shell.capture { _ in a.boot() }
        #expect(await said(a, containing: "Dropped 1 unread reply in 1 session"))
        #expect(!(await said(a, containing: "after a crash")))
    }

    @Test func aFirstStartSaysNothingOfRestarts() async throws {
        let (a, p) = Shell.app()
        _ = await Shell.capture { _ in a.boot() }
        _ = await said(a, containing: "Sonari ready")
        #expect(!(await said(a, containing: "restarted")))
        #expect(Temp.exists(p.crashFiles(shadow: true).runMarker))
    }

    /// A shadow app beside a real one in the same HOME: it neither reads the real
    /// marker as a crash nor consumes, writes or clears the real crash-detection files.
    @Test func aShadowAppLeavesTheRealCrashFilesAlone() async throws {
        let (a, p) = Shell.app()
        try Files.write(Data("999".utf8), to: p.crashFiles(shadow: false).runMarker)
        try Files.write(ExitNote(unread: 4, sessions: 1).encode(), to: p.crashFiles(shadow: false).exitNote)
        _ = await Shell.capture { _ in a.boot() }
        _ = await said(a, containing: "Sonari ready")
        #expect(!(await said(a, containing: "restarted")))
        a.recordCleanExit()
        #expect(Files.read(p.crashFiles(shadow: false).runMarker) == Data("999".utf8))
        #expect(Files.read(p.crashFiles(shadow: false).exitNote).flatMap(ExitNote.decode) == ExitNote(unread: 4, sessions: 1))
        #expect(Temp.exists(p.crashFiles(shadow: true).exitNote) && !Temp.exists(p.crashFiles(shadow: true).runMarker))
    }

    @Test func aCleanExitWritesCountsAndClearsTheMarker() async throws {
        let (a, p) = Shell.app()
        a.recordCleanExit()
        #expect(!Temp.exists(p.crashFiles(shadow: true).exitNote), "an app that never booted has no marker to clear and no note to write")
        _ = await Shell.capture { _ in a.boot() }
        a.send(.control(.stop))  // muted: text accrues
        a.send(.agent(Event(session: "A", label: "web", kind: .status(.turnStart))))
        a.send(.agent(Event(session: "A", label: "web", kind: .prose(text: "One. Two. Three.\n", turn: "t", message: "m", index: 0, final: true))))
        let expected = ExitNote(state: a.state)
        try #require(expected.unread >= 3 && expected.sessions == 1)
        a.recordCleanExit()
        let noteData = try #require(Files.read(p.crashFiles(shadow: true).exitNote))
        #expect(ExitNote.decode(noteData) == expected)
        #expect(!Temp.exists(p.crashFiles(shadow: true).runMarker))
    }
}

/// The two restart tests that take a real chord live in the chord group: a
/// registered chord makes its app the one `Hotkeys.current` points at, so they
/// must not overlap the dispatch test in `M3ShellKillTests`.
extension M3ShellKillTests {
    @MainActor
    struct RestartChordTests {
        let rt = RestartTests()

        /// The restart line follows the startup line and comes before a refused chord.
        @Test func theRestartLineFollowsTheStartupLine() async throws {
            let (a, p) = Shell.app(Config(keys: ["hush": "ctrl+opt+cmd+shift+f3", "stop": "ctrl+opt+cmd+shift+f3"]))
            try Files.write(ExitNote(unread: 2, sessions: 1).encode(), to: p.crashFiles(shadow: true).exitNote)
            _ = await Shell.capture { _ in a.boot() }
            #expect(await rt.said(a, containing: "is taken"))
            let all = Tier.allCases.flatMap { (a.engines[$0] as! RecorderEngine).said }
            #expect(all.first?.hasPrefix("Sonari ready") == true)
            let restart = try #require(all.firstIndex { $0.hasPrefix("Sonari restarted") })
            let taken = try #require(all.firstIndex { $0.contains("is taken") })
            #expect(restart > 0 && restart < taken, "\(all)")
        }

        /// The status reply carries the clock and the refused chords, for doctor.
        @Test func statusCarriesNowAndTheRefusedChords() async throws {
            let (a, _) = Shell.app(Config(keys: ["hush": "ctrl+opt+cmd+shift+f4", "stop": "ctrl+opt+cmd+shift+f4"]))
            _ = await Shell.capture { _ in a.boot() }
            let (code, body, _) = CtlRouteTests().call(a, "status")
            #expect(code == 200)
            let report = try JSONDecoder().decode(StatusReport.self, from: Data(body.utf8))
            #expect(report.unregistered == ["stop"])
            #expect(abs((report.now ?? 0) - Date().timeIntervalSince1970) < 5)
            #expect(report.version == Identity.version)
        }
    }
}
