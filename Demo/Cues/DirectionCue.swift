import AeroSpatialPortableCore

public enum DirectionCue {
    /// A coarse orientation cue only. Not a substitute for visual line of sight.
    public static func label(relativeBearing: Double) -> String {
        guard relativeBearing.isFinite else { return "Direction unavailable" }
        let a = Angle.signedDegrees(relativeBearing)
        switch a {
        case -22.5..<22.5: return "Ahead"
        case 22.5..<67.5: return "Front right"
        case 67.5..<112.5: return "Right"
        case 112.5..<157.5: return "Behind right"
        case -67.5..<(-22.5): return "Front left"
        case -112.5..<(-67.5): return "Left"
        case -157.5..<(-112.5): return "Behind left"
        default: return "Behind"
        }
    }

    /// Simple stereo preview pan, not binaural HRTF or certified spatial localization.
    public static func stereoPan(relativeBearing: Double) -> Double {
        guard relativeBearing.isFinite else { return 0 }
        return NativeGeometry.pan(relativeBearingDegrees: relativeBearing) ?? 0
    }
}
