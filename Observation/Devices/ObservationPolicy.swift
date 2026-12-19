import AeroSpatialPortableCore
import Foundation

/// Times are monotonic host seconds. Receipt time is not camera capture time.
public enum ObservationPolicy {
    public static func fresh(_ sample: Double?, at now: Double, limit: Double = 2) -> Bool {
        guard let sample, sample.isFinite, sample >= 0, now.isFinite,
              limit.isFinite, limit >= 0 else { return false }
        return now >= sample && now - sample <= limit
    }

    public static func hostTime(measured: Date, wall: Date, uptime: Double) -> Double? {
        let age = wall.timeIntervalSince(measured)
        guard age.isFinite, age >= 0, age <= 2, uptime.isFinite, uptime >= age else { return nil }
        return uptime - age
    }
}

/// Only an independently reviewed, session-bound bench observation may authorize pitch.
/// Never persist a grant, inherit it after reconnection, or infer it from component presence.
public struct BenchReview: Sendable {
    public let session: UUID
    public let model: String
    public let firmware: String
    public let observedAt: Double

    public init?(session: UUID, model: String, firmware: String, observedAt: Double,
                 propellersRemoved: Bool, controllerReady: Bool, pitchVerified: Bool) {
        guard propellersRemoved, controllerReady, pitchVerified,
              AircraftProfile.identify(model).isInitialBenchTarget,
              firmware.range(of: #"^[0-9]+(\.[0-9]+){1,5}$"#, options: .regularExpression) != nil,
              firmware.utf8.count <= 64, observedAt.isFinite, observedAt >= 0 else { return nil }
        self.session = session
        self.model = model
        self.firmware = firmware
        self.observedAt = observedAt
    }

    public func permits(session: UUID, model: String, firmware: String, now: Double) -> Bool {
        self.session == session && self.model == model && self.firmware == firmware &&
        ObservationPolicy.fresh(observedAt, at: now, limit: 60)
    }
}

public extension AircraftSnapshot {
    mutating func expireMeasurements(at now: Double) {
        let current = connected && ObservationPolicy.fresh(uptime, at: now)
        if !current {
            position = nil
            altitudeMeters = nil
            headingDegrees = nil
            velocityENU = nil
            aircraftAttitudeDegrees = nil
        }
        if !current || (source == .dji && !ObservationPolicy.fresh(gimbalUptime, at: now, limit: 0.5)) {
            gimbalPitchDegrees = nil
            gimbalAttitudeDegrees = nil
            gimbalUptime = nil
        }
        if !current || (source == .dji && !ObservationPolicy.fresh(batteryUptime, at: now)) {
            batteryPercent = nil
            batteryUptime = nil
        }
    }
}
