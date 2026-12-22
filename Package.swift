// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "AeroSpatialCore",
    platforms: [.iOS(.v17), .macOS("27.0")],
    products: [
        .library(name: "AeroSpatialCore", targets: ["AeroSpatialCore"]),
        .library(name: "AeroSpatialPortableCore", targets: ["AeroSpatialPortableCore"]),
        .library(name: "AeroSpatialObservation", targets: ["AeroSpatialObservation"]),
        .library(name: "AeroSpatialDemo", targets: ["AeroSpatialDemo"]),
        .executable(name: "aerospatial-replay", targets: ["AeroSpatialReplay"]),
        .executable(name: "aerospatial-scenario", targets: ["AeroSpatialScenario"]),
        .executable(name: "aerospatial-bench", targets: ["AeroSpatialBench"])
    ],
    targets: [
        .target(name: "AeroSpatialNative", path: "Kernel", exclude: ["CMakeLists.txt", "Tools", "AeroSpatialConfig.cmake.in"], publicHeadersPath: "include", cxxSettings: [.headerSearchPath(".")]),
        .target(name: "AeroSpatialPortableCore", dependencies: ["AeroSpatialNative"], path: "Core"),
        .target(name: "AeroSpatialObservation", dependencies: ["AeroSpatialPortableCore", "AeroSpatialNative"], path: "Observation"),
        .target(name: "AeroSpatialDemo", dependencies: ["AeroSpatialObservation", "AeroSpatialPortableCore", "AeroSpatialNative"], path: "Demo"),
        .target(name: "AeroSpatialCore", dependencies: ["AeroSpatialPortableCore", "AeroSpatialObservation", "AeroSpatialDemo"], path: "Compatibility"),
        .executableTarget(name: "AeroSpatialReplay", dependencies: ["AeroSpatialPortableCore"], path: "Commands", exclude: ["ScenarioCommand.swift", "BenchCommand.swift"], sources: ["ReplayCommand.swift"]),
        .executableTarget(name: "AeroSpatialScenario", dependencies: ["AeroSpatialPortableCore", "AeroSpatialDemo"], path: "Commands", exclude: ["ReplayCommand.swift", "BenchCommand.swift"], sources: ["ScenarioCommand.swift"]),
        .executableTarget(name: "AeroSpatialBench", dependencies: ["AeroSpatialObservation"], path: "Commands", exclude: ["ReplayCommand.swift", "ScenarioCommand.swift"], sources: ["BenchCommand.swift"]),
        .testTarget(name: "AeroSpatialCoreTests", dependencies: ["AeroSpatialCore", "AeroSpatialPortableCore", "AeroSpatialObservation", "AeroSpatialDemo"], path: "Tests")
    ],
    cxxLanguageStandard: .cxx17
)
