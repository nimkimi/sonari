import Foundation
import SonariCore

/// The one door to `launchctl`. Tests use a fake; the real one runs a
/// state-changing call only for the account's own HOME, and then only
/// `enable`, `bootout` and `bootstrap` of this build's own label.
protocol Launchctl: Sendable {
    /// A state-changing call; its exit status.
    func run(_ args: [String]) -> Int32
    /// Read-only: is this service loaded (`launchctl print` succeeds)?
    func loaded(_ service: String) -> Bool
}

struct SystemLaunchctl: Launchctl {
    /// HOME is the account's passwd home (`Install.isRealHome`).
    let realHome: Bool

    /// The door for `home`: real only when it is the account's passwd home.
    static func forAccount(home: String, passwdHome: String? = getpwuid(getuid()).map { String(cString: $0.pointee.pw_dir) }) -> SystemLaunchctl {
        SystemLaunchctl(realHome: Install.isRealHome(home, passwdHome: passwdHome))
    }

    static let verbs: Set<String> = ["enable", "bootout", "bootstrap"]
    /// A refused call, as an exit status.
    static let refused: Int32 = -1

    /// A known verb aimed at exactly this build's own label, as a service
    /// (`gui/501/com.sonari`) or its plist (`/x/com.sonari.plist`). The label is
    /// a prefix of Sonari 0.x's agents' (`com.sonari.speechd`), so it is matched whole.
    static func allows(_ args: [String]) -> Bool {
        guard let verb = args.first, verbs.contains(verb) else { return false }
        let rest = args.dropFirst()
        func own(_ a: String) -> Bool {
            a.hasSuffix("/" + Identity.launchAgentLabel) || a.hasSuffix("/" + Identity.launchAgentLabel + ".plist")
        }
        func domain(_ a: String) -> Bool { a.hasPrefix("gui/") && !a.dropFirst(4).isEmpty && a.dropFirst(4).allSatisfy(\.isNumber) }
        return rest.contains(where: own) && rest.allSatisfy { own($0) || domain($0) }
    }

    func run(_ args: [String]) -> Int32 {
        guard realHome, Self.allows(args) else { return Self.refused }
        return Self.exec(args)
    }

    func loaded(_ service: String) -> Bool { Self.exec(["print", service]) == 0 }

    private static func exec(_ args: [String]) -> Int32 {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        p.arguments = args
        p.standardOutput = FileHandle.nullDevice
        p.standardError = FileHandle.nullDevice
        guard (try? p.run()) != nil else { return refused }
        p.waitUntilExit()
        return p.terminationStatus
    }
}
