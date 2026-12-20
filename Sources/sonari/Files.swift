import Darwin
import Foundation
import SonariCore

enum Files {
    static var home: String { ProcessInfo.processInfo.environment["HOME"] ?? NSHomeDirectory() }

    /// Temp file in the same directory, created with `mode` before any byte is
    /// written, then `rename(2)`. Foundation's `.atomic` is denied in the sandbox.
    static func write(_ data: Data, to path: String, mode: mode_t = 0o644) throws {
        let dir = (path as NSString).deletingLastPathComponent
        try FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        let tmp = "\(path).tmp-\(getpid())"
        unlink(tmp)
        let fd = open(tmp, O_WRONLY | O_CREAT | O_EXCL, mode)
        guard fd >= 0 else { throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO) }
        let ok = data.withUnsafeBytes { buf in
            var off = 0
            while off < buf.count {
                let n = Darwin.write(fd, buf.baseAddress! + off, buf.count - off)
                if n <= 0 { return false }
                off += n
            }
            return true
        }
        close(fd)
        guard ok, rename(tmp, path) == 0 else {
            unlink(tmp)
            throw POSIXError(.EIO)
        }
    }

    static func read(_ path: String) -> Data? { FileManager.default.contents(atPath: path) }

    /// 32 random bytes, hex: the header value. Created 0600 before it is written.
    static func ensureToken(_ paths: Paths) throws -> [UInt8] {
        if let d = read(paths.token), d.count == 64 { return Array(d) }
        var bytes = [UInt8](repeating: 0, count: 32)
        arc4random_buf(&bytes, bytes.count)
        let hex = Data(bytes.map { String(format: "%02x", $0) }.joined().utf8)
        try write(hex, to: paths.token, mode: 0o600)
        return Array(hex)
    }

    /// The token file's text; nil when there is none.
    static func readToken(_ paths: Paths) -> String? {
        read(paths.token).map { String(decoding: $0, as: UTF8.self) }
    }

    static func loadConfig(_ paths: Paths) -> Config {
        read(paths.config).map(Config.decode) ?? Config()
    }

    static func saveConfig(_ config: Config, _ paths: Paths) throws {
        try write(config.encode(), to: paths.config)
    }

    /// A stamp's age in seconds and its value, read once.
    static func readStamp(_ path: String) -> (age: Double, value: String)? {
        guard let s = read(path).flatMap({ String(data: $0, encoding: .utf8) }) else { return nil }
        let parts = s.split(separator: " ", maxSplits: 1)
        guard let t = parts.first.flatMap({ Double($0) }) else { return nil }
        return (Date().timeIntervalSince1970 - t, parts.count > 1 ? String(parts[1]) : "")
    }

    static func stamp(_ path: String, _ value: String = "") {
        try? write(Data("\(Date().timeIntervalSince1970) \(value)".utf8), to: path)
    }
}

/// Event kinds and counts only; never spoken text. One append-only fd, one
/// formatter, one write(2) per line, so lines from both queues never interleave.
enum Log {
    nonisolated(unsafe) private static var fd: Int32 = -1
    nonisolated(unsafe) private static let stamp = ISO8601DateFormatter()
    private static let lock = NSLock()

    static func open(_ path: String) {
        try? FileManager.default.createDirectory(atPath: (path as NSString).deletingLastPathComponent,
                                                 withIntermediateDirectories: true)
        fd = Darwin.open(path, O_WRONLY | O_CREAT | O_APPEND, 0o644)
    }

    static func write(_ line: String) {
        lock.lock()
        defer { lock.unlock() }
        guard fd >= 0 else { return }
        let entry = Array("\(stamp.string(from: Date())) \(line)\n".utf8)
        _ = entry.withUnsafeBytes { Darwin.write(fd, $0.baseAddress, $0.count) }
    }
}

/// Hops a callback onto the executor (the main queue), in arrival order.
func onMain(_ body: @escaping @MainActor () -> Void) {
    DispatchQueue.main.async { MainActor.assumeIsolated(body) }
}

/// `/usr/bin/say`, the last tier and the voice of last resort.
enum Say {
    static func process(voice: String?, wpm: Int? = nil, to file: String? = nil, text: String) -> Process {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/say")
        var args = voice.map { ["-v", $0] } ?? []
        if let wpm { args += ["-r", String(wpm)] }
        if let file { args += ["-o", file] }
        p.arguments = args + ["--", text]  // text starting with "-" is not an option
        return p
    }
}

/// Shadow runs: every sound sink prints one NDJSON line to stdout.
enum Recorder {
    nonisolated(unsafe) static var enabled = false
    /// Lane B: takes each line in place of stdout, so a test reads what a run would print.
    nonisolated(unsafe) static var tap: (([String: Any]) -> Void)?

    static func emit(_ fields: [String: Any]) {
        guard enabled else { return }
        if let tap { return tap(fields) }
        guard let d = try? JSONSerialization.data(withJSONObject: fields, options: [.sortedKeys]) else { return }
        try? FileHandle.standardOutput.write(contentsOf: d + Data("\n".utf8))
    }
}
