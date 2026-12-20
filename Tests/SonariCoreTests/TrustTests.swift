import Foundation
import Testing
@testable import SonariCore

@Suite struct PingTests {
    let token = String(repeating: "ab", count: 32)
    let down = "Sonari is down"
    let missing = "Sonari token missing"
    let stale = "Sonari token is stale. Restart Claude."

    func act(_ health: Health, env: String?, file: String?, age: Double? = nil, shadow: Bool = false) -> PingAction {
        pingAction(health: health, envToken: env, fileToken: file, stampAge: age, shadow: shadow)
    }

    @Test func healthyIsSilent() {
        #expect(act(.up, env: token, file: token) == .silent)
        // The file read back with its newline still matches.
        #expect(act(.up, env: token, file: token + "\n") == .silent)
    }

    @Test func downSaysSoDetachedOncePerTenMinutes() {
        #expect(act(.down, env: token, file: token) == .sayDetached(down))
        #expect(act(.down, env: nil, file: nil) == .sayDetached(down))
        #expect(act(.down, env: token, file: token, age: 599) == .silent)
        #expect(act(.down, env: token, file: token, age: 600) == .sayDetached(down))
    }

    /// The app is up, so the line goes through its queue, not a second voice.
    @Test func missingTokenThroughTheApp() {
        #expect(act(.up, env: nil, file: token) == .speakViaApp(missing))
        #expect(act(.up, env: "", file: token) == .speakViaApp(missing))
        #expect(act(.up, env: " \n", file: nil) == .speakViaApp(missing))
        #expect(act(.up, env: nil, file: token, age: 30) == .silent)
        #expect(act(.up, env: nil, file: token, age: 601) == .speakViaApp(missing))
    }

    @Test func staleTokenThroughTheApp() {
        let other = String(repeating: "cd", count: 32)
        #expect(act(.up, env: other, file: token) == .speakViaApp(stale))
        #expect(act(.up, env: other, file: token, age: 10) == .silent)
        // No file to compare with: nothing to say.
        #expect(act(.up, env: other, file: nil) == .silent)
        #expect(act(.up, env: other, file: "") == .silent)
    }

    /// A shadow run prints every line and never sounds; the stamp does not hold it.
    @Test func shadowPrints() {
        let other = String(repeating: "cd", count: 32)
        #expect(act(.down, env: token, file: token, shadow: true) == .printOnly(down))
        #expect(act(.down, env: token, file: token, age: 5, shadow: true) == .printOnly(down))
        #expect(act(.up, env: nil, file: token, shadow: true) == .printOnly(missing))
        #expect(act(.up, env: other, file: token, age: 5, shadow: true) == .printOnly(stale))
        #expect(act(.up, env: token, file: token, shadow: true) == .silent)
    }

    @Test func pingStampIsTenMinutes() {
        #expect(Ping.every == 600)
    }
}

@Suite struct RestartTests {
    let pending = "pending questions unknown until each session's next event."

    /// A shadow run keeps its own crash-detection files, so it never reads or clears a real app's.
    @Test func shadowCrashFilesAreItsOwn() {
        let p = Paths(home: "/h")
        #expect(p.crashFiles(shadow: false) == CrashFiles(runMarker: "/h/.sonari/running", exitNote: "/h/.sonari/exit-note.json"))
        #expect(p.crashFiles(shadow: true) == CrashFiles(runMarker: "/h/.sonari/running.shadow", exitNote: "/h/.sonari/exit-note.shadow.json"))
    }

    @Test func noteRoundTrip() {
        let note = ExitNote(unread: 3, sessions: 2)
        #expect(ExitNote.decode(note.encode()) == note)
        #expect(String(decoding: note.encode(), as: UTF8.self) == "{\"sessions\":2,\"unread\":3}")
        #expect(ExitNote.decode(Data("garbage".utf8)) == nil)
        #expect(ExitNote.decode(Data("{\"unread\":3}".utf8)) == nil)
        #expect(ExitNote.decode(Data("{\"unread\":-1,\"sessions\":0}".utf8)) == nil)
    }

    @Test func lines() {
        #expect(restartLine(note: ExitNote(unread: 3, sessions: 2), previousRun: false)
            == "Sonari restarted. Dropped 3 unread replies in 2 sessions; " + pending)
        #expect(restartLine(note: ExitNote(unread: 1, sessions: 1), previousRun: false)
            == "Sonari restarted. Dropped 1 unread reply in 1 session; " + pending)
        #expect(restartLine(note: ExitNote(unread: 0, sessions: 0), previousRun: false)
            == "Sonari restarted. Pending questions unknown until each session's next event.")
        #expect(restartLine(note: nil, previousRun: true) == "Sonari restarted after a crash; anything unread is gone.")
        #expect(restartLine(note: nil, previousRun: false) == nil)
        // A note means a clean exit, whatever the marker says.
        #expect(restartLine(note: ExitNote(unread: 2, sessions: 1), previousRun: true)?.hasPrefix("Sonari restarted. Dropped 2") == true)
    }

    /// A crash loop speaks no more often than the startup line: the crash line
    /// waits out the minute, a clean restart's count is always said.
    @Test func crashLineWaitsOutTheStartupThrottle() {
        #expect(restartLine(note: nil, previousRun: true, startedRecently: true) == nil)
        #expect(restartLine(note: nil, previousRun: true, startedRecently: false) == "Sonari restarted after a crash; anything unread is gone.")
        #expect(restartLine(note: ExitNote(unread: 2, sessions: 1), previousRun: false, startedRecently: true)?.hasPrefix("Sonari restarted. Dropped 2") == true)
    }

    /// Counted like the unmute line: queued sentences, not ask lines or receipts.
    @Test func noteFromState() {
        var h = Harness.booted()
        h.send(.control(.stop))
        h.drain()
        h.send(.say("a", "One. Two. Three."))
        h.send(.say("b", "Four."))
        h.send(.say("c", ""))
        #expect(ExitNote(state: h.state) == ExitNote(unread: 4, sessions: 2))
        #expect(ExitNote(state: State()) == ExitNote(unread: 0, sessions: 0))
    }
}

@Suite struct WatchdogTests {
    @Test func hungAfterTenSecondsWithoutABeat() {
        var w = Watchdog()
        w.arm(true, at: 100)
        #expect(w.tick(105) == .ok)
        #expect(w.tick(109.9) == .ok)
        #expect(w.tick(110) == .hung)
    }

    @Test func beatsKeepItAlive() {
        var w = Watchdog()
        w.arm(true, at: 0)
        for t in stride(from: 5.0, through: 60, by: 5) {
            #expect(w.tick(t) == .ok)
            w.beat(at: t + 0.01)
        }
    }

    /// Disarmed (no live session), nothing is hung however long it waits.
    @Test func disarmedNeverHung() {
        var w = Watchdog()
        #expect(w.tick(1000) == .ok)
        w.arm(true, at: 0)
        w.arm(false, at: 1)
        #expect(w.tick(50) == .ok)
    }

    /// Arming rebases the beat: an old beat is not a hang.
    @Test func armingRebases() {
        var w = Watchdog()
        w.beat(at: 0)
        w.arm(true, at: 100)
        #expect(w.tick(105) == .ok)
        // Arming again while armed does not move the beat.
        w.arm(true, at: 108)
        #expect(w.tick(110) == .hung)
    }

    /// A gap between ticks (the Mac slept) is not a hang: the clock restarts.
    @Test func sleepGapIsNotAHang() {
        var w = Watchdog()
        w.arm(true, at: 0)
        #expect(w.tick(5) == .ok)
        #expect(w.tick(3600) == .ok)
        #expect(w.tick(3605) == .ok)
        #expect(w.tick(3610) == .hung)
    }
}
