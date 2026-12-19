import Foundation

import AeroSpatialPortableCore

public struct HeadPose: Codable, Equatable, Sendable {
    public var yaw: Double
    public var pitch: Double
    public var roll: Double

    public init(yaw: Double, pitch: Double, roll: Double) {
        self.yaw = yaw
        self.pitch = pitch
        self.roll = roll
    }

    public var isFinite: Bool {
        yaw.isFinite && pitch.isFinite && roll.isFinite
    }
}

public struct HeadSample: Codable, Equatable, Sendable {
    /// Monotonic seconds since host boot, not Unix time.
    public var uptime: TimeInterval
    public var pose: HeadPose

    public init(uptime: TimeInterval, pose: HeadPose) {
        self.uptime = uptime
        self.pose = pose
    }
}

public enum AircraftSource: String, Codable, Sendable {
    case simulator
    case dji
}

public struct AircraftSnapshot: Codable, Equatable, Sendable {
    public var uptime: TimeInterval
    public var source: AircraftSource
    public var connected: Bool
    public var flying: Bool
    public var position: GeoPoint?
    public var altitudeMeters: Double?
    public var headingDegrees: Double?
    public var gimbalPitchDegrees: Double?
    public var batteryPercent: Int?
    public var gimbalUptime: TimeInterval?
    public var batteryUptime: TimeInterval?

    public init(
        uptime: TimeInterval,
        source: AircraftSource,
        connected: Bool,
        flying: Bool,
        position: GeoPoint? = nil,
        altitudeMeters: Double? = nil,
        headingDegrees: Double? = nil,
        gimbalPitchDegrees: Double? = nil,
        batteryPercent: Int? = nil
    ) {
        self.uptime = uptime
        self.source = source
        self.connected = connected
        self.flying = flying
        self.position = position
        self.altitudeMeters = altitudeMeters
        self.headingDegrees = headingDegrees
        self.gimbalPitchDegrees = gimbalPitchDegrees
        self.batteryPercent = batteryPercent
    }

    public var isValid: Bool {
        uptime.isFinite && uptime >= 0 &&
        (gimbalUptime.map { $0.isFinite && $0 >= 0 && $0 <= uptime } ?? true) &&
        (batteryUptime.map { $0.isFinite && $0 >= 0 && $0 <= uptime } ?? true) &&
        (position?.isValid ?? true) &&
        (altitudeMeters?.isFinite ?? true) &&
        (headingDegrees?.isFinite ?? true) &&
        (gimbalPitchDegrees?.isFinite ?? true) &&
        (batteryPercent.map { (0...100).contains($0) } ?? true)
    }
}
