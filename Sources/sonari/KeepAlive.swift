import AVFoundation

/// Bluetooth keep-alive: one `AVAudioEngine` loops a second of
/// silence so the headset's output stays awake and the first word is not
/// clipped. The core decides when it is on.
@MainActor
final class KeepAlive {
    /// A cold output needs this long before it plays what comes next.
    static let warmUp = 0.3

    private let recording: Bool
    let engine = AVAudioEngine()
    private let player = AVAudioPlayerNode()
    private let silence = AVAudioPCMBuffer(pcmFormat: AVAudioFormat(standardFormatWithSampleRate: 44_100, channels: 1)!,
                                           frameCapacity: 44_100)!
    private(set) var on = false
    private var warmAt = Date.distantPast
    /// Silence loops a stop ended: AVFoundation's word that each start had one playing.
    private(set) var loopsEnded = 0

    /// `recording`: a shadow run records the switch and opens no audio.
    init(recording: Bool) {
        self.recording = recording
        guard !recording else { return }
        silence.frameLength = silence.frameCapacity  // zero-filled
        engine.attach(player)
        engine.connect(player, to: engine.mainMixerNode, format: silence.format)
        // A headset connecting or leaving stops the engine; restart it.
        NotificationCenter.default.addObserver(forName: .AVAudioEngineConfigurationChange, object: engine, queue: .main) { [unowned self] _ in
            onMain { if self.on { self.start() } }
        }
    }

    func set(_ on: Bool) {
        guard on != self.on else { return }
        self.on = on
        Recorder.emit(["sink": "keep-alive", "on": on])
        if on { warmAt = Date().addingTimeInterval(Self.warmUp) }
        if recording { return }
        if on { start() } else { player.stop(); engine.stop() }
    }

    /// A stop clears the player's buffers, so every start loops the silence
    /// anew; stopping first keeps a restart from stacking a second loop.
    private func start() {
        do {
            try engine.start()
            player.stop()
            player.scheduleBuffer(silence, at: nil, options: .loops) { [weak self] in onMain { self?.loopsEnded += 1 } }
            player.play()
        } catch {
            Log.write("keepalive-failed")
        }
    }

    var isPlaying: Bool { engine.isRunning && player.isPlaying }

    /// Just switched on: the output may not be awake yet.
    var warming: Bool { on && warmAt.timeIntervalSinceNow > 0 }

    /// Runs `body` once the cold start has warmed up, so what follows is heard.
    func afterWarm(_ body: @escaping @MainActor () -> Void) {
        DispatchQueue.main.asyncAfter(deadline: .now() + max(0, warmAt.timeIntervalSinceNow)) { MainActor.assumeIsolated(body) }
    }
}
