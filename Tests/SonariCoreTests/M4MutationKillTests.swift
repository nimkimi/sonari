import Foundation
import Testing
@testable import SonariCore

/// Tests that kill the survivors of the M4 hand mutation pass in the core.

@Suite struct M4WatchdogKillTests {
    @Test func theSpecIntervalAndLimit() {
        #expect(Watchdog.interval == 5 && Watchdog.limit == 10)
    }

    /// Never armed, or disarmed: ticks closer together than the limit still
    /// must not call an old beat a hang (the sleep-gap reset cannot mask it).
    @Test func aWatchdogWithNoLiveSessionStaysSilentWhateverTheBeat() {
        var fresh = Watchdog()
        for t in [9.0, 18, 27, 36] { #expect(fresh.tick(t) == .ok, "never armed, t=\(t)") }
        var off = Watchdog()
        off.arm(true, at: 0)
        off.arm(false, at: 1)
        for t in [9.0, 18, 27, 36] { #expect(off.tick(t) == .ok, "disarmed, t=\(t)") }
    }

    /// A gap of 95 s with no beat is a sleep, not a hang; the clock restarts
    /// from there, so the hang is still caught 10 s later.
    @Test func aGapAboveTheLimitRestartsTheClock() {
        var w = Watchdog()
        w.arm(true, at: 0)
        #expect(w.tick(5) == .ok)
        #expect(w.tick(100) == .ok)
        #expect(w.tick(105) == .ok)
        #expect(w.tick(110) == .hung)
    }

    /// A gap of exactly the limit is not a sleep: 10 s without a beat is a hang.
    @Test func aGapOfExactlyTheLimitIsNotASleep() {
        var w = Watchdog()
        w.arm(true, at: 0)
        #expect(w.tick(10) == .hung)
    }
}

@Suite struct M4ExitNoteKillTests {
    @Test func zeroCountsAreANote() {
        #expect(ExitNote.decode(Data("{\"unread\":0,\"sessions\":0}".utf8)) == ExitNote(unread: 0, sessions: 0))
        #expect(ExitNote.decode(ExitNote(unread: 0, sessions: 0).encode()) == ExitNote(unread: 0, sessions: 0))
    }

    @Test func aNegativeCountIsNotANote() {
        #expect(ExitNote.decode(Data("{\"unread\":0,\"sessions\":-1}".utf8)) == nil)
        #expect(ExitNote.decode(Data("{\"unread\":-1,\"sessions\":0}".utf8)) == nil)
        #expect(ExitNote.decode(Data("{\"unread\":2,\"sessions\":-1}".utf8)) == nil)
    }
}

@Suite struct M4HooksKindKillTests {
    /// The block as a settings.json, with `change` applied to the hook list of `event`.
    func settings(_ event: String, hooks change: ([[String: Any]]) -> [[String: Any]]) -> Data {
        var all = Hooks.block["hooks"] as! [String: [[String: Any]]]
        var group = all[event]![0]
        group["hooks"] = change(group["hooks"] as! [[String: Any]])
        all[event] = [group]
        return try! JSONSerialization.data(withJSONObject: ["hooks": all])
    }

    @Test func theBlockItselfHasNoProblems() {
        #expect(Hooks.problems(Data(Hooks.json.utf8)) == [])
    }

    /// A command hook is not Sonari's http hook, though it carries its URL and token header.
    @Test func aCommandHookWithOurURLAndHeaderIsNotOurs() {
        var ours = Hooks.hook(.http)
        ours["type"] = "command"
        ours["command"] = "true"
        #expect(Hooks.problems(settings("UserPromptSubmit") { _ in [ours] }) == [.init(.missing, "UserPromptSubmit")])
        #expect(!Hooks.isOurs(ours))
        #expect(Hooks.isOurs(Hooks.hook(.http)))
    }

    /// An http hook whose command text is the ping path is not the dead-man command.
    @Test func anHTTPHookNamingThePingPathIsNotThePing() {
        let imposter: [String: Any] = ["type": "http", "command": Hooks.pingCommand, "timeout": 2]
        #expect(Hooks.problems(settings("Stop") { $0.filter { $0["type"] as? String == "http" } + [imposter] }) == [.init(.ping, "Stop")])
        #expect(!Hooks.isPing(imposter))
        #expect(Hooks.isPing(Hooks.hook(.ping)))
    }
}

@Suite struct M4DoctorKillTests {
    /// Three events are spelled out; four are counted.
    @Test func aListOfThreeEventsIsSpelledOut() {
        #expect(Doctor.list(["A", "B", "C"], noun: "events") == "A, B and C")
        #expect(Doctor.list(["A", "B", "C", "D"], noun: "events") == "4 events")
        let three = ["Stop", "SessionEnd", "Interrupt"].map { Hooks.Problem(.wrongURL, $0) }
        #expect(Doctor.hooksRow(.checked(three)).detail == "wrong hook URL for Stop, SessionEnd and Interrupt")
        let four = three + [Hooks.Problem(.wrongURL, "Elicitation")]
        #expect(Doctor.hooksRow(.checked(four)).detail == "wrong hook URL for 4 events")
    }
}

@Suite struct M4StatusAgeKillTests {
    @Test func everyBoundaryOfAnAge() {
        #expect(StatusReport.age(0.99) == "just now")
        #expect(StatusReport.age(1.0) == "1 s ago")
        #expect(StatusReport.age(1.5) == "1 s ago")
        #expect(StatusReport.age(59.9) == "59 s ago")
        #expect(StatusReport.age(60) == "1 min ago")
        #expect(StatusReport.age(3599) == "59 min ago")
        #expect(StatusReport.age(3600) == "1 h ago")
    }
}

@Suite struct M4HomeKillTests {
    @Test func theRootIsNotTrimmedAwayAndStaysItsOwnHome() {
        #expect(!Install.isRealHome("/", passwdHome: ""))
        #expect(Install.isRealHome("/", passwdHome: "/"))
        #expect(Install.isRealHome("/Users/x/", passwdHome: "/Users/x"))
        #expect(!Install.isRealHome("/Users/x", passwdHome: nil))
    }
}
