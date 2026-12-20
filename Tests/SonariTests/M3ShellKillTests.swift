import AVFoundation
import Carbon.HIToolbox
import Foundation
import Testing
import SonariCore
@testable import sonari

/// Tests that kill the survivors of the M3 hand mutation pass in the shell:
/// hot keys from a pressed chord to its verb, the app's wiring of them, the
/// keep-alive, and what a `/ctl` call persists. Each registers its own
/// throwaway chords (ctrl+opt+shift+F-keys): a second registration of a chord
/// in this process is refused, so no two tests share one.

/// What the recorder sinks printed, read through `Recorder.tap`.
final class Lines: @unchecked Sendable {
    private let lock = NSLock()
    private var all: [[String: Any]] = []
    func add(_ line: [String: Any]) { lock.lock(); all.append(line); lock.unlock() }
    var snapshot: [[String: Any]] { lock.lock(); defer { lock.unlock() }; return all }
    func sink(_ name: String) -> [[String: Any]] { snapshot.filter { $0["sink"] as? String == name } }
}

@MainActor
enum Shell {
    /// Engines call back into their app after the test body returns.
    static var alive: [App] = []

    /// A shadow app on a fresh home, with `config` saved there first.
    static func app(_ config: Config? = nil) -> (App, Paths) {
        let home = NSTemporaryDirectory() + "sonari-lane-b-\(UUID().uuidString)"
        try! FileManager.default.createDirectory(atPath: home, withIntermediateDirectories: true)
        let paths = Paths(home: home)
        if let config { try! Files.saveConfig(config, paths) }
        var o = DaemonOptions(); o.shadow = true
        let app = App(paths: paths, options: o)
        alive.append(app)
        return (app, paths)
    }

    /// Runs `body` with the recorder on and its lines caught, not printed.
    static func capture(_ body: (Lines) async throws -> Void) async rethrows -> Lines {
        let lines = Lines()
        Recorder.tap = { lines.add($0) }
        Recorder.enabled = true
        defer { Recorder.enabled = false; Recorder.tap = nil }
        try await body(lines)
        return lines
    }

    /// Polls until `condition` holds (3 s at most).
    static func eventually(_ condition: () -> Bool) async -> Bool {
        for _ in 0..<150 {
            if condition() { return true }
            try? await Task.sleep(for: .milliseconds(20))
        }
        return condition()
    }

    /// A hot-key press as Carbon delivers it to the application's handler.
    static func post(_ id: UInt32) {
        var event: EventRef?
        CreateEvent(nil, OSType(kEventClassKeyboard), UInt32(kEventHotKeyPressed), 0, EventAttributes(kEventAttributeNone), &event)
        var key = EventHotKeyID(signature: OSType(0x534E_5249), id: id)
        SetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID),
                          MemoryLayout<EventHotKeyID>.size, &key)
        SendEventToEventTarget(event, GetApplicationEventTarget())
        ReleaseEvent(event)
    }
}

final class Pressed: @unchecked Sendable {
    var verbs: [Verb] = []
}

/// One serial group for what reads the recorder, registers chords or opens audio:
/// `Hotkeys.current` is the last instance made, and `Recorder.tap` is global, so
/// two of these must never run at once.
@MainActor
@Suite(.serialized) struct M3ShellKillTests {
    @MainActor
    struct HotkeyDispatchTests {
        /// A pressed chord reaches the verb of its own control, not another's.
        @Test func eachChordPressReachesItsOwnVerb() async {
            let pressed = Pressed()
            let h = Hotkeys { pressed.verbs.append($0) }
            var refused: [String] = []
            let lines = await Shell.capture { _ in
                refused = h.register(keys: ["stop": "ctrl+opt+shift+f13", "back": "ctrl+opt+shift+left"], only: true)
            }
            #expect(refused.isEmpty)
            #expect(lines.sink("hotkey").map { $0["registered"] as? Bool } == [true, true])
            #expect(h.verbs.count == 2 && h.verbs.values.contains(.stop) && h.verbs.values.contains(.back))
            for (n, (id, verb)) in h.verbs.sorted(by: { $0.key < $1.key }).enumerated() {
                Shell.post(id)
                let arrived = await Shell.eventually { pressed.verbs.count == n + 1 }
                #expect(arrived && pressed.verbs.last == verb, "id \(id)")
            }
            Shell.post(99)  // no chord has this id
            try? await Task.sleep(for: .milliseconds(100))
            #expect(pressed.verbs.count == 2)
        }

        /// A chord the system refuses is reported, spoken, recorded as not registered, and bound to nothing.
        @Test func aTakenChordIsRefused() async {
            let h = Hotkeys { _ in }
            var refused: [String] = []
            let lines = await Shell.capture { _ in
                refused = h.register(keys: ["hush": "ctrl+opt+shift+f15", "stop": "ctrl+opt+shift+f15"], only: true)
            }
            #expect(refused == ["Shortcut control option shift F15 is taken."])
            #expect(lines.sink("hotkey").map { $0["registered"] as? Bool } == [true, false])
            #expect(h.verbs.count == 1 && h.verbs.values.first == .hush)
        }

        /// A shadow run takes only the chords its config names.
        @Test func onlyTheNamedControlsRegister() async {
            let h = Hotkeys { _ in }
            let lines = await Shell.capture { _ in
                _ = h.register(keys: ["where": "ctrl+opt+shift+f16"], only: true)
            }
            #expect(lines.sink("hotkey").map { $0["name"] as? String } == ["where"])
        }
    }

    @MainActor
    struct AppWiringTests {
        /// Boot registers the config's chords, and only those in a shadow run.
        @Test func bootRegistersOnlyTheConfiguredChords() async {
            let (named, _) = Shell.app(Config(keys: ["decision": "ctrl+opt+shift+f17"]))
            let lines = await Shell.capture { _ in named.boot() }
            #expect(lines.sink("hotkey").map { $0["name"] as? String } == ["decision"])
            #expect(lines.sink("hotkey").first?["registered"] as? Bool == true)

            let (bare, _) = Shell.app()
            let none = await Shell.capture { _ in bare.boot() }
            #expect(none.sink("hotkey").isEmpty, "a shadow run never takes the ⌃⌘ defaults")
        }

        /// A pressed chord runs its control in the app.
        @Test func aPressedChordRunsItsControl() async throws {
            let (a, _) = Shell.app(Config(keys: ["stop": "ctrl+opt+shift+f18"]))
            _ = await Shell.capture { _ in a.boot() }
            let id = try #require(a.hotkeys?.verbs.first { $0.value == .stop }?.key)
            #expect(!a.state.muted)
            a.hotkeys?.press(id)
            #expect(a.state.muted && a.state.lastReply == "Muted.")
        }

        /// A refused chord is spoken, after the startup line.
        @Test func aRefusedChordIsSpokenAfterTheStartupLine() async throws {
            let (a, _) = Shell.app(Config(keys: ["hush": "ctrl+opt+shift+f19", "stop": "ctrl+opt+shift+f19"]))
            _ = await Shell.capture { _ in a.boot() }
            let notice = "Shortcut control option shift F19 is taken."
            // The self-test steps down the tiers when the recorder "speaks" too fast; the notice follows the last one.
            let said = { Tier.allCases.map { (a.engines[$0] as! RecorderEngine).said }.first { $0.contains(notice) } }
            let spoken = await Shell.eventually { said() != nil }
            #expect(spoken)
            #expect(said()?.first?.hasPrefix("Sonari ready") == true && said()?.last == notice, "\(said() ?? [])")
        }

        /// A shadow run opens no audio; the core's on and off both reach the keep-alive.
        @Test func keepAliveSwitchesOnAndOffWithoutAudio() async throws {
            let (a, _) = Shell.app()
            a.send(.boot(plan: VoiceResolver.plan(for: nil, voices: []), startTier: nil, speak: false))
            a.send(.agent(Event(session: "A", label: "web", kind: .status(.turnStart))))
            #expect(a.keepAlive.on && !a.keepAlive.isPlaying && !a.keepAlive.engine.isRunning, "recorded, no audio")
            try? await Task.sleep(for: .milliseconds(KeepAlive.warmUp * 1000 + 100))
            a.send(.agent(Event(session: "A", label: "web", kind: .status(.ended))))
            #expect(!a.keepAlive.on && !a.keepAlive.engine.isRunning)
        }

        /// A cold keep-alive holds the rest of its batch, all of it, until the output has warmed up.
        @Test func coldAskHoldsItsSoundAndSentenceForTheWarmUp() async throws {
            let (a, _) = Shell.app()
            a.send(.boot(plan: VoiceResolver.plan(for: nil, voices: []), startTier: nil, speak: false))
            let ask = Ask(key: "q1", type: .question, questions: [Ask.Question(text: "Which paragraph?", options: ["One", "Two"])])
            // Other tests' apps may print too while this waits: only this ask's sounds are read.
            let mine = { (lines: Lines) in lines.snapshot.compactMap { l -> String? in
                switch l["sink"] as? String {
                case "earcon" where l["earcon"] as? String == "needsYou": "earcon"
                case "synth" where (l["text"] as? String)?.contains("Which paragraph?") == true: "synth"
                default: nil
                }
            } }
            var early: [String] = []
            let lines = await Shell.capture { lines in
                a.send(.agent(Event(session: "A", label: "web", kind: .decision(ask))))
                early = mine(lines)
                try? await Task.sleep(for: .milliseconds(KeepAlive.warmUp * 1000 + 200))
            }
            #expect(early.isEmpty, "nothing sounds into a cold output")
            #expect(mine(lines) == ["earcon", "synth"], "after the warm-up: the earcon, then the sentence")
            #expect(lines.sink("synth").first { ($0["text"] as? String)?.contains("Which paragraph?") == true }?["text"] as? String
                    == "Question, session 1, web: Which paragraph? Option one: One. Option two: Two. Choose by number.")
        }

        /// The saved rate is the state's starting rate.
        @Test func theSavedRateIsTheStartingRate() {
            let (a, _) = Shell.app(Config(rate: 300))
            let (status, body, _) = CtlRouteTests().call(a, "faster")
            #expect(status == 200 && body == "{\"said\":\"325.\"}")
        }

        /// A rate alone, and a mode alone, are written to disk.
        @Test func rateAndModeEachPersistOnTheirOwn() throws {
            let (a, paths) = Shell.app()
            CtlRouteTests().call(a, "rate", "{\"value\":250}").2()
            #expect(try Config.decode(#require(Files.read(paths.config))).rate == 250)
            let (b, bPaths) = Shell.app()
            CtlRouteTests().call(b, "mode", "{\"value\":\"alerts\"}").2()
            #expect(try Config.decode(#require(Files.read(bPaths.config))).mode == .alerts)
        }

        @Test func badValueMessagesAreTheCallersToRead() {
            let (a, _) = Shell.app()
            #expect(CtlRouteTests().call(a, "mode", "{\"value\":\"loud\"}").1 == "{\"error\":\"mode needs full, finals or alerts\"}")
            #expect(CtlRouteTests().call(a, "rate", "{\"value\":\"fast\"}").1 == "{\"error\":\"rate needs a number\"}")
        }
    }

    @MainActor
    struct KeepAliveWiringTests {
        /// The core sends a change only; a repeat is ignored, so the warm-up is not re-armed.
        @Test func aRepeatedSwitchIsIgnoredAndRecorded() async {
            let lines = await Shell.capture { _ in
                let k = KeepAlive(recording: true)
                k.set(true); k.set(true)
                k.set(false); k.set(false)
            }
            #expect(lines.sink("keep-alive").map { $0["on"] as? Bool } == [true, false])
        }

        /// A cold output gets 300 ms.
        @Test func theWarmUpIsThreeHundredMilliseconds() { #expect(KeepAlive.warmUp == 0.3) }

        /// Off stops the engine itself, not only the player.
        @Test func offStopsTheEngine() {
            let k = KeepAlive(recording: false)
            k.set(true)
            #expect(k.engine.isRunning)
            k.set(false)
            #expect(!k.engine.isRunning)
        }

        /// A headset coming or going stops the engine: it restarts while on, and stays stopped while off.
        @Test func aConfigurationChangeRestartsOnlyWhileOn() async {
            let k = KeepAlive(recording: false)
            k.set(true)
            k.engine.stop()
            NotificationCenter.default.post(name: .AVAudioEngineConfigurationChange, object: k.engine)
            let restarted = await Shell.eventually { k.engine.isRunning }
            #expect(restarted)
            k.set(false)
            NotificationCenter.default.post(name: .AVAudioEngineConfigurationChange, object: k.engine)
            try? await Task.sleep(for: .milliseconds(150))
            #expect(!k.engine.isRunning)
        }
    }
}
