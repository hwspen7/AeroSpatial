import AeroSpatialPortableCore
import Foundation

/// A location-free, opt-in observation record for a local developer console.
public struct StudioDeviceDiagnostic: Encodable, Sendable {
    public enum Source: String, Encodable, Sendable {
        case simulation
        case deviceAdapter = "device-adapter"
    }

    public static let marker = "AEROSPATIAL_DIAGNOSTIC "
    private let schema = "aerospatial.device-diagnostics/1"
    private let stream: String
    private let sequence: UInt64
    private let observed_unix_ms: UInt64
    private let device_uptime_ns: String
    private let source: Source
    private let connected: Bool
    private let decoded_frames: UInt64
    private let callback_failures: UInt64
    private let thermal_level: Int
    private let includes_exposure_time = false
    private let hardware_attested = false

    public init(stream: String, sequence: UInt64, wallMilliseconds: UInt64, uptimeNanoseconds: UInt64,
                source: Source, connected: Bool, decodedFrames: UInt64, callbackFailures: UInt64, thermalLevel: Int) {
        self.stream = stream
        self.sequence = sequence
        observed_unix_ms = wallMilliseconds
        device_uptime_ns = String(uptimeNanoseconds)
        self.source = source
        self.connected = connected
        decoded_frames = decodedFrames
        callback_failures = callbackFailures
        thermal_level = thermalLevel
    }

    public func wireLine() throws -> String {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        return Self.marker + String(decoding: try encoder.encode(self), as: UTF8.self)
    }
}
