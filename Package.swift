// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "sonari",
    platforms: [.macOS(.v14)],
    targets: [
        .target(name: "SonariCore"),
        .executableTarget(name: "sonari", dependencies: ["SonariCore"]),
        .testTarget(name: "SonariCoreTests", dependencies: ["SonariCore"]),
        .testTarget(name: "SonariTests", dependencies: ["sonari", "SonariCore"]),
    ],
    swiftLanguageModes: [.v6]
)
