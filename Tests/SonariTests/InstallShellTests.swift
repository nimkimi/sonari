// M4 shell: install and uninstall, and the launchctl door. Every home is a fresh temp dir;
// the real launchctl is never asked to change a thing.

import Darwin
import Foundation
import Testing
import SonariCore
@testable import sonari

/// A launchctl that records and answers from a table.
final class FakeLaunchctl: Launchctl, @unchecked Sendable {
    private let lock = NSLock()
    private var _calls: [[String]] = []
    private var _asked: [String] = []
    /// Verbs that fail.
    var failing: Set<String> = []
    /// Verbs whose first N calls fail, as launchd does while it tears a job down.
    var failFirst: [String: Int] = [:]
    var loadedServices: Set<String> = []

    var calls: [[String]] { lock.lock(); defer { lock.unlock() }; return _calls }
    var asked: [String] { lock.lock(); defer { lock.unlock() }; return _asked }

    func run(_ args: [String]) -> Int32 {
        lock.lock(); defer { lock.unlock() }
        _calls.append(args)
        let verb = args.first ?? ""
        if let n = failFirst[verb], n > 0 { failFirst[verb] = n - 1; return 5 }
        return failing.contains(verb) ? 5 : 0
    }

    func loaded(_ service: String) -> Bool {
        lock.lock(); defer { lock.unlock() }
        _asked.append(service)
        return loadedServices.contains(service)
    }
}

enum Temp {
    static func home() -> Paths {
        let d = NSTemporaryDirectory() + "sonari-m4-\(UUID().uuidString)"
        try! FileManager.default.createDirectory(atPath: d, withIntermediateDirectories: true)
        return Paths(home: d)
    }

    /// A stand-in binary to install.
    static func binary(_ p: Paths) -> String {
        let path = p.home + "/built-sonari"
        try! Files.write(Data("#!/bin/sh\necho built\n".utf8), to: path, mode: 0o755)
        return path
    }

    static func mode(_ path: String) -> Int? {
        (try? FileManager.default.attributesOfItem(atPath: path))?[.posixPermissions] as? Int
    }

    static func exists(_ path: String) -> Bool {
        // lstat: a link counts, dangling or not.
        var st = stat()
        return lstat(path, &st) == 0
    }

    /// Every file and link under `root`, relative, sorted.
    static func tree(_ root: String) -> [String] {
        let en = FileManager.default.enumerator(atPath: root)
        return (en?.allObjects as? [String] ?? []).sorted()
    }
}

@Suite struct InstallExecutorTests {
    func install(_ p: Paths, real: Bool = false, lc: FakeLaunchctl = FakeLaunchctl()) throws -> [String] {
        try Installer.install(paths: p, binary: Temp.binary(p), realHome: real, uid: 501, launchctl: lc, retryDelay: 0)
    }

    /// The done-when: files only, with the modes and the plist the plan names.
    @Test func installUnderAnotherHomeWritesFilesAndNoLaunchctl() throws {
        let p = Temp.home()
        let lc = FakeLaunchctl()
        let out = try install(p, lc: lc).joined(separator: "\n")
        #expect(lc.calls.isEmpty)
        #expect(out.contains("launchctl skipped"))
        #expect(Temp.mode(p.binary) == 0o755 && Temp.mode(p.token) == 0o600 && Temp.mode(p.config) == 0o644 && Temp.mode(p.plist) == 0o644)
        #expect(try FileManager.default.destinationOfSymbolicLink(atPath: p.cliLink) == p.binary)
        #expect(Files.read(p.binary) == Files.read(p.home + "/built-sonari"))
        let plistData = try #require(Files.read(p.plist))
        let plist = try #require(PropertyListSerialization.propertyList(from: plistData, format: nil) as? [String: Any])
        #expect(plist["Label"] as? String == "com.sonari")
        #expect(plist["ProgramArguments"] as? [String] == [p.binary, "daemon"])
        #expect(plist["KeepAlive"] as? Bool == true && plist["LimitLoadToSessionType"] as? String == "Aqua")
        #expect(plist["StandardOutPath"] as? String == p.log && plist["StandardErrorPath"] as? String == p.log)
        let configData = try #require(Files.read(p.config))
        #expect(Config.decode(configData) == Config())
    }

    @Test func installNeverPrintsTheToken() throws {
        let p = Temp.home()
        let out = try install(p).joined(separator: "\n")
        let tokenData = try #require(Files.read(p.token))
        let token = String(decoding: tokenData, as: UTF8.self)
        #expect(token.count == 64 && !out.contains(token))
        #expect(out.contains(Hooks.exportLine) && out.contains("restart Claude Code"))
    }

    @Test func installForTheRealHomeEnablesBootsOutThenBootstraps() throws {
        let p = Temp.home()
        let lc = FakeLaunchctl()
        let out = try install(p, real: true, lc: lc).joined(separator: "\n")
        #expect(lc.calls == [["enable", "gui/501/com.sonari"], ["bootout", "gui/501/com.sonari"], ["bootstrap", "gui/501", p.plist]])
        #expect(!out.contains("launchctl skipped"))
    }

    @Test func aFailingBootoutMeansNotLoadedAndAFailingBootstrapIsAnError() throws {
        let p = Temp.home()
        let lc = FakeLaunchctl()
        lc.failing = ["bootout"]
        let out = try install(p, real: true, lc: lc).joined(separator: "\n")
        #expect(out.contains("(not loaded)") && lc.calls.count == 3)

        lc.failing = ["bootstrap"]
        #expect(throws: Installer.Failure.self) { try install(p, real: true, lc: lc) }
        #expect(lc.calls.filter { $0.first == "bootstrap" }.count == 1 + Installer.bootstrapAttempts, "one from the first install, then every try")
    }

    /// Right after a bootout launchd may still be tearing the old job down, and
    /// bootstrap fails (error 5) for a moment: it is retried, so install leaves it running.
    @Test func aBootstrapRightAfterBootoutIsRetried() throws {
        let p = Temp.home()
        let lc = FakeLaunchctl()
        lc.failFirst = ["bootstrap": 2]
        let out = try install(p, real: true, lc: lc)
        #expect(lc.calls == [["enable", "gui/501/com.sonari"], ["bootout", "gui/501/com.sonari"]] + Array(repeating: ["bootstrap", "gui/501", p.plist], count: 3))
        #expect(out.contains("launchctl bootstrap gui/501 \(p.plist)"))
        #expect(Installer.bootstrapAttempts == 5)
    }

    /// The real pause between tries: a short one.
    @Test func retriesWaitBetweenTries() throws {
        let p = Temp.home()
        let lc = FakeLaunchctl()
        lc.failFirst = ["bootstrap": 1]
        let t = Date()
        _ = try Installer.install(paths: p, binary: Temp.binary(p), realHome: true, uid: 501, launchctl: lc, retryDelay: 0.2)
        let took = Date().timeIntervalSince(t)
        #expect(took >= 0.2 && took < 1.0)
    }

    @Test func reinstallKeepsTokenAndConfigAndReplacesTheRest() throws {
        let p = Temp.home()
        _ = try install(p)
        let token = Files.read(p.token)
        try Files.saveConfig(Config(voice: "Alex", rate: 250), p)
        try Files.write(Data("stale".utf8), to: p.plist)
        let out = try install(p).joined(separator: "\n")
        #expect(Files.read(p.token) == token)
        #expect(Files.loadConfig(p).voice == "Alex" && Files.loadConfig(p).rate == 250)
        #expect(String(decoding: Files.read(p.plist)!, as: UTF8.self).contains("com.sonari"))
        #expect(out.contains("kept \(p.config)") && out.contains("kept \(p.token)"))
    }

    @Test func theInstalledBinaryInstallingItselfIsNotACopyOntoItself() throws {
        let p = Temp.home()
        _ = try install(p)
        let before = Files.read(p.binary)
        _ = try Installer.install(paths: p, binary: p.binary, realHome: false, uid: 501, launchctl: FakeLaunchctl())
        #expect(Files.read(p.binary) == before && !before!.isEmpty)
    }

    @Test func aFileAtTheLinkPathIsLeftAlone() throws {
        let p = Temp.home()
        try Files.write(Data("mine".utf8), to: p.cliLink)
        #expect(throws: Installer.Failure.self) { try install(p) }
        #expect(Files.read(p.cliLink) == Data("mine".utf8))
    }

    /// A link someone else made is theirs, dangling or not: install refuses it and leaves it.
    @Test func aForeignLinkAtTheLinkPathIsLeftAlone() throws {
        // Our binary by another spelling is someone else's link too: the text is compared, never resolved.
        for other in ["/usr/bin/true", "/nowhere/sonari", "{bin}/../bin/sonari"] {
            let p = Temp.home()
            let target = other.replacingOccurrences(of: "{bin}", with: p.binDir)
            try FileManager.default.createDirectory(atPath: p.localBin, withIntermediateDirectories: true)
            try FileManager.default.createSymbolicLink(atPath: p.cliLink, withDestinationPath: target)
            #expect(throws: Installer.Failure.self) { try install(p) }
            #expect((try? FileManager.default.destinationOfSymbolicLink(atPath: p.cliLink)) == target)
        }
    }

    /// Uninstall removes only our link, dangling or not, and says when it leaves another thing there.
    @Test func uninstallRemovesOnlyOurLink() throws {
        let fm = FileManager.default
        func uninstall(_ p: Paths) throws -> [String] {
            try Installer.uninstall(paths: p, realHome: false, uid: 501, launchctl: FakeLaunchctl())
        }
        // A regular file the user put there.
        let file = Temp.home()
        try Files.write(Data("mine".utf8), to: file.cliLink)
        #expect(try uninstall(file).contains("left \(file.cliLink): not a link to \(file.binary)"))
        #expect(Files.read(file.cliLink) == Data("mine".utf8))
        // A link of someone else's, to a file and dangling.
        // Our binary by another spelling is someone else's link too: the text is compared, never resolved.
        for other in ["/usr/bin/true", "/nowhere/sonari", "{bin}/../bin/sonari"] {
            let p = Temp.home()
            let target = other.replacingOccurrences(of: "{bin}", with: p.binDir)
            try fm.createDirectory(atPath: p.localBin, withIntermediateDirectories: true)
            try fm.createSymbolicLink(atPath: p.cliLink, withDestinationPath: target)
            #expect(try uninstall(p).contains("left \(p.cliLink): not a link to \(p.binary)"))
            #expect((try? fm.destinationOfSymbolicLink(atPath: p.cliLink)) == target)
        }
        // Ours, dangling (the binary already gone): removed.
        let ours = Temp.home()
        try fm.createDirectory(atPath: ours.localBin, withIntermediateDirectories: true)
        try fm.createSymbolicLink(atPath: ours.cliLink, withDestinationPath: ours.binary)
        #expect(try uninstall(ours).contains("removed \(ours.cliLink)"))
        #expect(!Temp.exists(ours.cliLink))
        // Nothing there: nothing said about it.
        #expect(!(try uninstall(ours)).contains { $0.contains(ours.cliLink) })
    }

    @Test func uninstallRemovesExactlyWhatInstallWroteAndKeepsConfigAndToken() throws {
        let p = Temp.home()
        _ = Temp.binary(p)
        let before = Temp.tree(p.home)  // the stand-in binary only
        _ = try install(p)
        let lc = FakeLaunchctl()
        let out = try Installer.uninstall(paths: p, realHome: false, uid: 501, launchctl: lc).joined(separator: "\n")
        #expect(lc.calls.isEmpty && out.contains("launchctl skipped"))
        let left = Temp.tree(p.home).filter { !before.contains($0) }
        #expect(left == [".local", ".local/bin", ".sonari", ".sonari/config.json", ".sonari/token", "Library",
                         "Library/LaunchAgents"], "\(left)")
        #expect(out.contains("Kept \(p.appDir)"))
        // Again, with nothing there: nothing to do, nothing wrong.
        _ = try Installer.uninstall(paths: p, realHome: false, uid: 501, launchctl: lc)
    }

    @Test func uninstallForTheRealHomeBootsOut() throws {
        let p = Temp.home()
        let lc = FakeLaunchctl()
        _ = try Installer.uninstall(paths: p, realHome: true, uid: 501, launchctl: lc)
        #expect(lc.calls == [["bootout", "gui/501/com.sonari"]])
    }

    /// Sonari 0.x's agents' plists and an unrelated binary survive install and uninstall.
    @Test func legacyAgentsAndStrangersAreNeverTouched() throws {
        let p = Temp.home()
        let decoys = [p.launchAgents + "/com.sonari.speechd.plist", p.launchAgents + "/com.sonari.hotkeyd.plist",
                      p.localBin + "/other"]
        for d in decoys { try Files.write(Data(d.utf8), to: d) }
        _ = try install(p)
        for d in decoys { #expect(Files.read(d) == Data(d.utf8), "after install: \(d)") }
        _ = try Installer.uninstall(paths: p, realHome: false, uid: 501, launchctl: FakeLaunchctl())
        for d in decoys { #expect(Files.read(d) == Data(d.utf8), "after uninstall: \(d)") }
    }
}

/// No test hands a real-home door anything, and a stranger door only a domain
/// that does not exist: a mutant that lets a call through cannot touch a live agent.
@Suite struct LaunchctlDoorTests {
    @Test func aStrangerHomeRefusesEvenOwnLabels() {
        let door = SystemLaunchctl(realHome: false)
        #expect(door.run(["bootout", "gui/99999/com.sonari"]) == SystemLaunchctl.refused)
        #expect(door.run(["bootstrap", "gui/99999", "/x/com.sonari.plist"]) == SystemLaunchctl.refused)
        #expect(door.run(["enable", "gui/99999/com.sonari"]) == SystemLaunchctl.refused)
    }

    @Test func onlyEnableBootoutAndBootstrapOfOwnLabel() {
        for args in [["enable", "gui/501/com.sonari"], ["bootout", "gui/501/com.sonari"],
                     ["bootstrap", "gui/501", "/x/com.sonari.plist"]] {
            #expect(SystemLaunchctl.allows(args), "\(args)")
        }
        for args in [["kickstart", "-k", "gui/501/com.sonari"], ["enable", "gui/501/com.sonari.speechd"],
                     ["enable", "gui/501/com.sonari.hotkeyd"],
                     ["disable", "gui/501/com.sonari"], ["load", "/x/com.sonari.plist"], ["unload", "/x/com.sonari.plist"],
                     ["bootout", "gui/501/com.sonari.speechd"], ["bootout", "gui/501/com.sonari.hotkeyd"],
                     ["bootstrap", "gui/501", "/x/com.sonari.speechd.plist"], ["bootstrap", "gui/501", "/x/com.sonari.hotkeyd.plist"],
                     // Another app's label, and a call that also names one of Sonari 0.x's agents.
                     ["enable", "gui/501/com.sonari.next"], ["bootout", "gui/501/com.sonari.next"],
                     ["bootstrap", "gui/501", "/x/com.sonari.next.plist"],
                     ["bootout", "gui/501/com.sonari", "gui/501/com.sonari.speechd"], []] {
            #expect(!SystemLaunchctl.allows(args), "\(args)")
        }
    }

    @Test func printingAnUnknownServiceIsFalse() {
        #expect(!SystemLaunchctl(realHome: false).loaded("gui/\(getuid())/com.sonari.no-such-service-m4-test"))
    }
}
