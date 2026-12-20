import Foundation
import SonariCore

/// The one door to `launchctl`. Tests use a fake; the real one runs a
/// state-changing call only for the account's own HOME, and then only what
/// `Install.doorAllows` lets through.
protocol Launchctl: Sendable {
    /// A state-changing call; its exit status.
    func run(_ args: [String]) -> Int32
    /// Read-only: is this service loaded (`launchctl print` succeeds)?
    func loaded(_ service: String) -> Bool
    /// Read-only: the login session's value of `name`; nil when unset.
    func getenv(_ name: String) -> String?
}

struct SystemLaunchctl: Launchctl {
    /// HOME is the account's passwd home (`Install.isRealHome`).
    let realHome: Bool

    /// The door for `home`: real only when it is the account's passwd home.
    static func forAccount(home: String, passwdHome: String? = getpwuid(getuid()).map { String(cString: $0.pointee.pw_dir) }) -> SystemLaunchctl {
        SystemLaunchctl(realHome: Install.isRealHome(home, passwdHome: passwdHome))
    }

    /// A refused call, as an exit status.
    static let refused: Int32 = -1

    func run(_ args: [String]) -> Int32 {
        guard realHome, Install.doorAllows(args) else { return Self.refused }
        return Self.exec(args)
    }

    func loaded(_ service: String) -> Bool { Self.exec(["print", service]) == 0 }

    func getenv(_ name: String) -> String? {
        let out = Pipe()
        guard Self.exec(["getenv", name], stdout: out.fileHandleForWriting) == 0 else { return nil }
        try? out.fileHandleForWriting.close()
        let value = String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self).trimmingCharacters(in: .newlines)
        return value.isEmpty ? nil : value
    }

    private static func exec(_ args: [String], stdout: FileHandle = .nullDevice) -> Int32 {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        p.arguments = args
        p.standardOutput = stdout
        p.standardError = FileHandle.nullDevice
        guard (try? p.run()) != nil else { return refused }
        p.waitUntilExit()
        return p.terminationStatus
    }
}
