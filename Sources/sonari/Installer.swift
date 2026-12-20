import Darwin
import Foundation
import SonariCore

/// Runs the core's install and uninstall plans. Everything it touches comes
/// from the plan and `paths`; `launchctl` only through the runner it is given.
enum Installer {
    struct Failure: Error, CustomStringConvertible {
        let description: String
    }

    /// Tries of a `bootstrap`: right after a `bootout`, launchd may still be
    /// tearing the old job down and refuse it (error 5) for a moment.
    static let bootstrapAttempts = 5

    /// Runs `plan` in order and returns one line per step. A failing `bootout`
    /// means the agent was not loaded, and a failing `unsetenv` does not keep
    /// uninstall from removing the files; a `bootstrap` that still fails after
    /// `bootstrapAttempts` tries, `retryDelay` seconds apart, is an error.
    static func run(_ plan: [InstallAction], paths: Paths, launchctl: Launchctl, retryDelay: Double = 0.5) throws -> [String] {
        var said: [String] = []
        let fm = FileManager.default
        for action in plan {
            switch action {
            case let .mkdir(path):
                try fm.createDirectory(atPath: path, withIntermediateDirectories: true)
            case let .copy(from, to, mode):
                // The installed copy reinstalling itself has nothing to copy.
                guard realpath(from) != realpath(to) else { continue }
                guard let data = Files.read(from) else { throw Failure(description: "cannot read \(from)") }
                try Files.write(data, to: to, mode: mode_t(mode))
                said.append("wrote \(to)")
            case let .write(path, content, mode, replace):
                if !replace && fm.fileExists(atPath: path) { said.append("kept \(path)"); continue }
                try Files.write(Data(content.utf8), to: path, mode: mode_t(mode))
                said.append("wrote \(path)")
            case .ensureToken:
                let existed = fm.fileExists(atPath: paths.token)
                _ = try Files.ensureToken(paths)
                said.append(existed ? "kept \(paths.token)" : "wrote \(paths.token)")
            case let .symlink(path, target):
                // Only a link of ours is replaced; anything else someone put there is not.
                if isLink(path, to: target) { unlink(path) }
                else if exists(path) { throw Failure(description: "\(path) exists and is not a link to \(target); left alone") }
                try fm.createSymbolicLink(atPath: path, withDestinationPath: target)
                said.append("linked \(path)")
            case let .launchctl(args):
                var status = launchctl.run(args)
                if args.first == "bootstrap" {
                    for _ in 1..<bootstrapAttempts where status != 0 {
                        Thread.sleep(forTimeInterval: retryDelay)
                        status = launchctl.run(args)
                    }
                }
                if status != 0 && args.first != "bootout" && args.first != "unsetenv" {
                    throw Failure(description: "launchctl \(args.joined(separator: " ")) failed (\(status))")
                }
                said.append("launchctl \(args.joined(separator: " "))"
                            + (status == 0 ? "" : args.first == "bootout" ? " (not loaded)" : " (failed)"))
            case let .remove(path):
                if unlink(path) == 0 { said.append("removed \(path)") }
            case let .removeLink(path, target):
                if isLink(path, to: target) { if unlink(path) == 0 { said.append("removed \(path)") } }
                else if exists(path) { said.append("left \(path): not a link to \(target)") }
            case let .rmdir(path):
                if rmdir(path) == 0 { said.append("removed \(path)") }
            }
        }
        return said
    }

    /// Install, then what to do next. Prints nothing about the token's value.
    static func install(paths: Paths, binary: String, realHome: Bool, uid: Int, launchctl: Launchctl,
                        retryDelay: Double = 0.5) throws -> [String] {
        let plan = Install.plan(paths: paths, binary: binary, realHome: realHome, uid: uid)
        var lines = try run(plan, paths: paths, launchctl: launchctl, retryDelay: retryDelay)
        if !realHome { lines.append("launchctl skipped: HOME is not this account's home, so files only.") }
        lines += ["",
                  "Next:",
                  "  1. Apps opened after Sonari starts get the token on their own; restart the Claude app once if it",
                  "     is already open. For shells that do not inherit it (ssh), add this line to your shell profile:",
                  "       \(Hooks.exportLine)",
                  "  2. sonari hooks    prints the hook block to paste into ~/.claude/settings.json",
                  "  3. sonari doctor   checks the result"]
        return lines
    }

    static func uninstall(paths: Paths, realHome: Bool, uid: Int, launchctl: Launchctl) throws -> [String] {
        var lines = try run(Install.uninstallPlan(paths: paths, realHome: realHome, uid: uid), paths: paths, launchctl: launchctl)
        if !realHome { lines.append("launchctl skipped: HOME is not this account's home, so files only.") }
        lines.append("Kept \(paths.appDir) (config, token). Delete it by hand to remove them.")
        return lines
    }

    /// A link whose own text is `target`, dangling or not; never resolved.
    private static func isLink(_ path: String, to target: String) -> Bool {
        (try? FileManager.default.destinationOfSymbolicLink(atPath: path)) == target
    }

    /// Anything at `path`, a dangling link included.
    private static func exists(_ path: String) -> Bool {
        var st = stat()
        return lstat(path, &st) == 0
    }

    private static func realpath(_ path: String) -> String {
        URL(fileURLWithPath: path).resolvingSymlinksInPath().path
    }
}
