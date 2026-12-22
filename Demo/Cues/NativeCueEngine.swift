import AeroSpatialPortableCore
import AeroSpatialObservation
import Foundation
import AeroSpatialNative

/// Call from a serial worker. Target must be relative to the listener in meters.
public final class NativeCueEngine {
    private let handle: OpaquePointer
    public init?() {
        guard let engine = as_cue_engine_create() else { return nil }
        handle = engine
    }
    deinit { as_cue_engine_destroy(handle) }
    public func step(sequence: UInt64, mapped: UInt64, receipt: UInt64, uncertainty: UInt64,
                     head: HeadPose, target: SpatialVector) -> (azimuth: Double, elevation: Double, range: Double)? {
        let angles = [head.yaw, head.pitch, head.roll]
        let enu = [target.east, target.north, target.up]
        var output = [Double](repeating: 0, count: 3)
        guard as_cue_engine_step(handle, sequence, mapped, receipt, uncertainty,
                                 angles, enu, &output) == 1 else { return nil }
        return (output[0], output[1], output[2])
    }
}
