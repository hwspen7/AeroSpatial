import Foundation

public enum Angle {
    /// Returns the shortest signed angle in [-180, 180).
    public static func signedDegrees(_ value: Double) -> Double {
        guard value.isFinite else { return .nan }
        let wrapped = (value + 180).truncatingRemainder(dividingBy: 360)
        return (wrapped < 0 ? wrapped + 360 : wrapped) - 180
    }

    public static func compassDegrees(_ value: Double) -> Double {
        guard value.isFinite else { return .nan }
        let wrapped = value.truncatingRemainder(dividingBy: 360)
        return wrapped < 0 ? wrapped + 360 : wrapped
    }
}

public struct RelativePosition: Equatable, Sendable {
    public var distanceMeters: Double
    public var bearingDegrees: Double
    public var relativeBearingDegrees: Double

    public init(distanceMeters: Double, bearingDegrees: Double, relativeBearingDegrees: Double) {
        self.distanceMeters = distanceMeters
        self.bearingDegrees = bearingDegrees
        self.relativeBearingDegrees = relativeBearingDegrees
    }
}

public enum Geodesy {
    public static func relativePosition(from observer: GeoPoint,
                                        to target: GeoPoint,
                                        observerHeadingDegrees: Double) -> RelativePosition? {
        guard observer.isValid, target.isValid, observerHeadingDegrees.isFinite else { return nil }
        guard let point = NativeGeometry.geodesic(from: observer, to: target) else { return nil }
        return RelativePosition(
            distanceMeters: point.distanceMeters, bearingDegrees: point.bearingDegrees,
            relativeBearingDegrees: Angle.signedDegrees(point.bearingDegrees - observerHeadingDegrees))
    }
}
