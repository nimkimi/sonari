import Foundation
import Testing
@testable import SonariCore

@Suite struct InstallTests {
    let p = Paths(home: "/tmp/h")

    func plan(realHome: Bool) -> [InstallAction] {
        Install.plan(paths: p, binary: "/build/sonari", realHome: realHome, uid: 501)
    }

    /// Every path exact, every write's mode set; config and token never replaced.
    @Test func planUnderASacrificialHome() {
        #expect(plan(realHome: false) == [
            .mkdir("/tmp/h/.sonari/bin"),
            .copy(from: "/build/sonari", to: "/tmp/h/.sonari/bin/sonari", mode: 0o755),
            .write("/tmp/h/.sonari/config.json", content: String(decoding: Config().encode(), as: UTF8.self),
                   mode: 0o644, replace: false),
            .ensureToken("/tmp/h/.sonari/token"),
            .mkdir("/tmp/h/Library/LaunchAgents"),
            .write("/tmp/h/Library/LaunchAgents/com.sonari.plist", content: Install.plist(p), mode: 0o644, replace: true),
            .mkdir("/tmp/h/.local/bin"),
            .symlink("/tmp/h/.local/bin/sonari", to: "/tmp/h/.sonari/bin/sonari"),
        ])
    }

    @Test func launchctlOnlyForTheRealHome() {
        #expect(!plan(realHome: false).contains { if case .launchctl = $0 { true } else { false } })
        #expect(!Install.uninstallPlan(paths: p, realHome: false, uid: 501).contains { if case .launchctl = $0 { true } else { false } })
        // A disabled label refuses to bootstrap (error 5): enable comes first.
        #expect(plan(realHome: true).suffix(3) == [
            .launchctl(["enable", "gui/501/com.sonari"]),
            .launchctl(["bootout", "gui/501/com.sonari"]),
            .launchctl(["bootstrap", "gui/501", "/tmp/h/Library/LaunchAgents/com.sonari.plist"]),
        ])
        #expect(plan(realHome: true).dropLast(3) == plan(realHome: false)[...])
        // The token leaves the login session after the app that sets it is gone.
        #expect(Install.uninstallPlan(paths: p, realHome: true, uid: 501).prefix(2) == [
            .launchctl(["bootout", "gui/501/com.sonari"]),
            .launchctl(["unsetenv", "SONARI_TOKEN"]),
        ])
        #expect(Install.uninstallPlan(paths: p, realHome: true, uid: 501).dropFirst(2)
            == Install.uninstallPlan(paths: p, realHome: false, uid: 501)[...])
        // Every call a plan makes is one the door lets through.
        for case let .launchctl(args) in plan(realHome: true) + Install.uninstallPlan(paths: p, realHome: true, uid: 501) {
            #expect(Install.doorAllows(args), "\(args)")
        }
    }

    /// A real app hands its token to the login session, so apps opened later
    /// (the Claude app, not a shell) send it; a shadow run never does.
    @Test func startPlanSetsTheTokenOnlyOutsideShadow() {
        #expect(Install.startPlan(token: "abc", shadow: false) == [["setenv", "SONARI_TOKEN", "abc"]])
        #expect(Install.startPlan(token: "abc", shadow: true) == [])
        for args in Install.startPlan(token: "abc", shadow: false) { #expect(Install.doorAllows(args)) }
    }

    @Test func doorAllowsOnlyEnableBootoutAndBootstrapOfOwnLabel() {
        for args in [["enable", "gui/501/com.sonari"], ["bootout", "gui/501/com.sonari"],
                     ["bootstrap", "gui/501", "/x/com.sonari.plist"]] {
            #expect(Install.doorAllows(args), "\(args)")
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
            #expect(!Install.doorAllows(args), "\(args)")
        }
    }

    /// The environment forms: exactly `setenv SONARI_TOKEN <value>` and `unsetenv SONARI_TOKEN`.
    @Test func doorAllowsOnlyTheTokenVariable() {
        #expect(Install.doorAllows(["setenv", "SONARI_TOKEN", "abc"]))
        #expect(Install.doorAllows(["unsetenv", "SONARI_TOKEN"]))
        for args in [["setenv", "PATH", "/x"], ["setenv", "DYLD_INSERT_LIBRARIES", "/x.dylib"], ["setenv", "sonari_token", "abc"],
                     ["setenv", "SONARI_TOKEN"], ["setenv", "SONARI_TOKEN", ""], ["setenv", "SONARI_TOKEN", "abc", "PATH", "/x"],
                     ["setenv", "SONARI_TOKEN", "abc", "extra"], ["setenv", "gui/501/com.sonari", "abc"],
                     ["unsetenv", "PATH"], ["unsetenv", "SONARI_TOKEN", "PATH"], ["unsetenv"], ["setenv"],
                     ["getenv", "SONARI_TOKEN"], ["unsetenv", "com.sonari"]] {
            #expect(!Install.doorAllows(args), "\(args)")
        }
    }

    /// Uninstall removes what install wrote, exactly, and keeps config and token
    /// (the user's settings, and the file their shell profile reads).
    @Test func uninstallIsTheInverse() {
        #expect(Install.uninstallPlan(paths: p, realHome: false, uid: 501) == [
            .removeLink("/tmp/h/.local/bin/sonari", to: "/tmp/h/.sonari/bin/sonari"),
            .remove("/tmp/h/Library/LaunchAgents/com.sonari.plist"),
            .remove("/tmp/h/.sonari/bin/sonari"),
            .rmdir("/tmp/h/.sonari/bin"),
        ])
        var written: Set<String> = []
        for a in plan(realHome: false) {
            switch a {
            case let .copy(_, to, _): written.insert(to)
            case let .write(path, _, _, replace) where replace: written.insert(path)
            case let .symlink(path, _): written.insert(path)
            default: break
            }
        }
        let removed = Set(Install.uninstallPlan(paths: p, realHome: false, uid: 501).compactMap {
            switch $0 {
            case let .remove(path), let .removeLink(path, _): path
            default: nil
            }
        })
        #expect(removed == written)
    }

    /// Never an agent of Sonari 0.x; never outside HOME.
    @Test func staysInsideHomeAndOffTheOldAgents() {
        let actions = plan(realHome: true) + Install.uninstallPlan(paths: p, realHome: true, uid: 501)
        var paths: [String] = []
        for a in actions {
            switch a {
            case let .mkdir(x), let .remove(x), let .rmdir(x), let .write(x, _, _, _), let .ensureToken(x): paths.append(x)
            case let .copy(_, to, _): paths.append(to)
            case let .symlink(x, to), let .removeLink(x, to): paths += [x, to]
            case let .launchctl(args): paths += args.filter { $0.hasPrefix("/") }
                #expect(!args.joined(separator: " ").contains("com.sonari.speechd"))
                #expect(!args.joined(separator: " ").contains("com.sonari.hotkeyd"))
                #expect(!args.joined(separator: " ").contains("com.sonari.next"))
            }
        }
        for x in paths {
            #expect(x.hasPrefix("/tmp/h/"), "\(x)")
            #expect(!x.contains("*"), "\(x)")
        }
        for x in [p.binDir, p.plist, p.cliLink, p.binary] { #expect(paths.contains(x)) }
    }

    @Test func plistContent() throws {
        let data = Data(Install.plist(p).utf8)
        let d = try PropertyListSerialization.propertyList(from: data, format: nil) as! [String: Any]
        #expect(d["Label"] as? String == "com.sonari")
        #expect(d["ProgramArguments"] as? [String] == ["/tmp/h/.sonari/bin/sonari", "daemon"])
        #expect(d["KeepAlive"] as? Bool == true)
        #expect(d["LimitLoadToSessionType"] as? String == "Aqua")
        #expect(d["StandardOutPath"] as? String == "/tmp/h/Library/Logs/sonari.log")
        #expect(d["StandardErrorPath"] as? String == "/tmp/h/Library/Logs/sonari.log")
        // Hooks wait on the app: launchd must not throttle its CPU and IO.
        #expect(d["ProcessType"] as? String == "Interactive")
        #expect(d.count == 7)
        // A home with XML's special characters still parses.
        let odd = Paths(home: "/Users/a&b <c>")
        let o = try PropertyListSerialization.propertyList(from: Data(Install.plist(odd).utf8), format: nil) as! [String: Any]
        #expect((o["ProgramArguments"] as? [String])?.first == "/Users/a&b <c>/.sonari/bin/sonari")
    }

    @Test func realHome() {
        #expect(Install.isRealHome("/Users/n", passwdHome: "/Users/n"))
        #expect(Install.isRealHome("/Users/n/", passwdHome: "/Users/n"))
        #expect(!Install.isRealHome("/tmp/h", passwdHome: "/Users/n"))
        #expect(!Install.isRealHome("/Users/n", passwdHome: nil))
        #expect(!Install.isRealHome("", passwdHome: ""))
    }
}
