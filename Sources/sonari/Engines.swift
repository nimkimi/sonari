import AppKit
import AVFoundation
import SonariCore

/// One speech engine. Signals carry the utterance id; the reducer ignores
/// stale ones, so a stop never needs to wait for a callback.
@MainActor
protocol Engine: AnyObject {
    var onSignal: (Int, SpeechSignal) -> Void { get set }
    func speak(id: Int, text: String, voice: String?, wpm: Int)
    func stop()
}

@MainActor
final class AVEngine: NSObject, Engine, AVSpeechSynthesizerDelegate {
    var onSignal: (Int, SpeechSignal) -> Void = { _, _ in }
    private let synth = AVSpeechSynthesizer()
    private var current: (id: Int, utterance: AVSpeechUtterance, words: Int)?
    private let volume: Float

    init(volume: Float) {
        self.volume = volume
        super.init()
        synth.delegate = self
    }

    func speak(id: Int, text: String, voice: String?, wpm: Int) {
        let u = AVSpeechUtterance(string: text)
        if let voice { u.voice = AVSpeechSynthesisVoice(identifier: voice) }
        u.rate = RateMap.engineRate(wpm: wpm, tier: .av)
        u.volume = volume
        current = (id, u, 0)
        synth.speak(u)
    }

    func stop() {
        current = nil
        synth.stopSpeaking(at: .immediate)
    }

    /// Runs `body` on main only if `u` is still the current utterance.
    private nonisolated func ifCurrent(_ u: AVSpeechUtterance, _ body: @escaping @MainActor (AVEngine, Int) -> Void) {
        let ref = ObjectIdentifier(u)
        onMain {
            guard let c = self.current, ObjectIdentifier(c.utterance) == ref else { return }
            body(self, c.id)
        }
    }

    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didStart u: AVSpeechUtterance) {
        ifCurrent(u) { e, id in e.onSignal(id, .started) }
    }

    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, willSpeakRangeOfSpeechString r: NSRange, utterance u: AVSpeechUtterance) {
        ifCurrent(u) { e, _ in e.current?.words += 1 }
    }

    /// Our own stop clears `current` first, so a cancel seen here came from
    /// the system (a route change, a device loss): a failure.
    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didCancel u: AVSpeechUtterance) {
        ifCurrent(u) { e, id in
            e.current = nil
            e.onSignal(id, .failed)
        }
    }

    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didFinish u: AVSpeechUtterance) {
        ifCurrent(u) { e, id in
            let words = e.current?.words
            e.current = nil
            e.onSignal(id, .finished(words: words))
        }
    }
}

/// `/usr/bin/say`, one process per sentence. Launch is the start signal.
@MainActor
final class SayEngine: Engine {
    var onSignal: (Int, SpeechSignal) -> Void = { _, _ in }
    private var current: (id: Int, process: Process)?
    /// Real-speech shadow pass: render to a file instead of the speakers.
    private let silentTo: String?

    init(silentTo: String?) { self.silentTo = silentTo }

    func speak(id: Int, text: String, voice: String?, wpm: Int) {
        let p = Say.process(voice: voice, wpm: Int(RateMap.engineRate(wpm: wpm, tier: .say)), to: silentTo, text: text)
        p.terminationHandler = { proc in
            let ok = proc.terminationStatus == 0 && proc.terminationReason == .exit
            onMain {
                guard let c = self.current, c.process === proc else { return }
                self.current = nil
                self.onSignal(c.id, ok ? .finished(words: nil) : .failed)
            }
        }
        current = (id, p)
        do {
            try p.run()
            onSignal(id, .started)
        } catch {
            current = nil
            onSignal(id, .failed)
        }
    }

    func stop() {
        guard let c = current else { return }
        current = nil
        c.process.terminate()
    }
}

/// Shadow default: records the utterance and reports start and finish itself.
@MainActor
final class RecorderEngine: Engine {
    var onSignal: (Int, SpeechSignal) -> Void = { _, _ in }
    private var current: Int?
    /// What it was asked to say, in order (lane B).
    private(set) var said: [String] = []

    func speak(id: Int, text: String, voice: String?, wpm: Int) {
        current = id
        said.append(text)
        onMain {
            guard self.current == id else { return }
            self.onSignal(id, .started)
            onMain {
                guard self.current == id else { return }
                self.current = nil
                self.onSignal(id, .finished(words: wordCount(text)))
            }
        }
    }

    func stop() { current = nil }
}

@MainActor
enum Earcons {
    static func play(_ e: Earcon, config: Config) {
        let name = config.earcon(e)
        Recorder.emit(["sink": "earcon", "earcon": e.rawValue, "sound": name])
        guard !Recorder.enabled else { return }
        NSSound(named: NSSound.Name(name))?.play()
    }
}

/// Every voice each engine lists, for resolution and `sonari voice`.
enum VoiceCatalog {
    static func all() -> [VoiceEntry] {
        let av = AVSpeechSynthesisVoice.speechVoices().map { VoiceEntry(tier: .av, name: $0.name, identifier: $0.identifier) }
        return av + VoiceResolver.parseSayListing(sayListing())
    }

    static func sayListing() -> String {
        let p = Say.process(voice: "?", text: "")
        p.arguments = ["-v", "?"]
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = FileHandle.nullDevice
        guard (try? p.run()) != nil else { return "" }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return String(decoding: data, as: UTF8.self)
    }
}
