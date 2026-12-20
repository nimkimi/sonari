import Foundation

/// One step of `sonari install` or `uninstall`, run in order by the shell.
public enum InstallAction: Sendable, Equatable {
    case mkdir(String)
    case copy(from: String, to: String, mode: Int)
    /// Temp file plus rename, created with `mode`. `replace: false` writes
    /// only when the file is absent (config).
    case write(String, content: String, mode: Int, replace: Bool)
    /// A fresh random token, 0600, only when none exists; never in the plan itself.
    case ensureToken(String)
    /// Replaces our link already at `path` (one to `to`); anything else there is refused.
    case symlink(String, to: String)
    /// Only for the real HOME. A failing `bootout` means it was not loaded.
    case launchctl([String])
    /// One exact file; a missing one is fine.
    case remove(String)
    /// A link, only when it points at `to`; anything else there is left alone.
    case removeLink(String, to: String)
    /// Only when empty.
    case rmdir(String)
}

/// The install plan from Identity paths only: no globs, and never Sonari 0.x's
/// `com.sonari.speechd`/`hotkeyd` agents.
public enum Install {
    /// `binary`: the running executable. `realHome`: HOME is the account's passwd home.
    public static func plan(paths p: Paths, binary: String, realHome: Bool, uid: Int) -> [InstallAction] {
        var a: [InstallAction] = [
            .mkdir(p.binDir),
            .copy(from: binary, to: p.binary, mode: 0o755),
            .write(p.config, content: String(decoding: Config().encode(), as: UTF8.self), mode: 0o644, replace: false),
            .ensureToken(p.token),
            .mkdir(p.launchAgents),
            .write(p.plist, content: plist(p), mode: 0o644, replace: true),
            .mkdir(p.localBin),
            .symlink(p.cliLink, to: p.binary),
        ]
        // A disabled label refuses to bootstrap (error 5), so it is enabled first.
        if realHome {
            a += [.launchctl(["enable", service(uid)]), .launchctl(["bootout", service(uid)]),
                  .launchctl(["bootstrap", "gui/\(uid)", p.plist])]
        }
        return a
    }

    /// The inverse. Config and token stay: the user's settings, and the file their
    /// shell profile's export line reads.
    public static func uninstallPlan(paths p: Paths, realHome: Bool, uid: Int) -> [InstallAction] {
        (realHome ? [.launchctl(["bootout", service(uid)])] : [])
            + [.removeLink(p.cliLink, to: p.binary), .remove(p.plist), .remove(p.binary), .rmdir(p.binDir)]
    }

    static func service(_ uid: Int) -> String { "gui/\(uid)/\(Identity.launchAgentLabel)" }

    /// The LaunchAgent: kept alive, Aqua sessions only, logs to the app's log.
    /// `Interactive`: hooks wait on the app, and an unspecified ProcessType
    /// lets launchd throttle its CPU and IO.
    public static func plist(_ p: Paths) -> String {
        let d: [String: Any] = [
            "Label": Identity.launchAgentLabel,
            "ProgramArguments": [p.binary, "daemon"],
            "KeepAlive": true,
            "ProcessType": "Interactive",
            "LimitLoadToSessionType": "Aqua",
            "StandardOutPath": p.log,
            "StandardErrorPath": p.log,
        ]
        // Safe: every value is a plist type.
        let data = try! PropertyListSerialization.data(fromPropertyList: d, format: .xml, options: 0)
        return String(decoding: data, as: UTF8.self)
    }

    /// launchctl runs only when HOME is the account's own: a sacrificial HOME
    /// gets files and nothing else.
    public static func isRealHome(_ home: String, passwdHome: String?) -> Bool {
        func trimmed(_ s: String) -> String { s.count > 1 && s.hasSuffix("/") ? String(s.dropLast()) : s }
        guard let passwdHome, !home.isEmpty else { return false }
        return trimmed(home) == trimmed(passwdHome)
    }
}
