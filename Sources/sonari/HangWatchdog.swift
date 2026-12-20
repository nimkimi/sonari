import Foundation
import SonariCore

/// The hang watchdog. launchd restarts crashes, not hangs: while
/// sessions are live a timer on its own queue asks the executor (the main
/// queue) to beat every 5 s, and 10 s without one is a hang. With no live
/// session there is no timer.
final class HangWatchdog: @unchecked Sendable {
    private let lock = NSLock()
    private var dog = Watchdog()
    private let queue = DispatchQueue(label: "sonari.watchdog")
    private var timer: DispatchSourceTimer?
    /// The running timer's period, nil before `start`.
    private(set) var every: Double?
    private let clock: @Sendable () -> Double
    /// Runs work on the executor.
    private let hop: @Sendable (@escaping @Sendable () -> Void) -> Void
    private let onHang: @Sendable () -> Void

    init(clock: @escaping @Sendable () -> Double = { ProcessInfo.processInfo.systemUptime },
         hop: @escaping @Sendable (@escaping @Sendable () -> Void) -> Void = { DispatchQueue.main.async(execute: $0) },
         onHang: @escaping @Sendable () -> Void) {
        self.clock = clock
        self.hop = hop
        self.onHang = onHang
    }

    /// Sessions are live (any numbered session) or not.
    func arm(_ live: Bool) {
        lock.lock(); defer { lock.unlock() }
        dog.arm(live, at: clock())
        schedule()
    }

    /// Whether sessions are live, as last armed.
    var isArmed: Bool { lock.lock(); defer { lock.unlock() }; return dog.armed }

    /// Whether the timer exists: only once started and while armed.
    var isTicking: Bool { lock.lock(); defer { lock.unlock() }; return timer != nil }

    func start(interval: Double = Watchdog.interval) {
        lock.lock(); defer { lock.unlock() }
        every = interval
        schedule()
    }

    /// Under `lock`. The timer runs only while started and armed, so an idle
    /// app has none; a tenth of the period as leeway lets the system batch it.
    private func schedule() {
        guard let every, dog.armed else { timer?.cancel(); timer = nil; return }
        guard timer == nil else { return }
        let t = DispatchSource.makeTimerSource(queue: queue)
        t.schedule(deadline: .now() + every, repeating: every, leeway: .milliseconds(Int(every * 100)))
        t.setEventHandler { [self] in tick() }
        t.resume()
        timer = t
    }

    /// One timer fire. Unarmed it does nothing (a fire racing a disarm).
    func tick() {
        lock.lock()
        let (verdict, armed) = (dog.tick(clock()), dog.armed)
        lock.unlock()
        if verdict == .hung { return onHang() }
        guard armed else { return }
        hop { [self] in
            lock.lock(); defer { lock.unlock() }
            dog.beat(at: clock())
        }
    }
}
