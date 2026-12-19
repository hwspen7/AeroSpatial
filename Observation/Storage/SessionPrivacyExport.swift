import AeroSpatialPortableCore
import Foundation

/// Compatibility with the historical observation-field privacy policy.
public enum SessionPrivacyExport {
    public typealias Failure = SessionRedaction.Failure

    @discardableResult
    public static func prepare(source: URL, destination: URL) throws -> Int {
        let schema = try SessionRedaction.Schema(name: "observation-session",
                     permittedFields: ["yaw", "pitch", "roll", "gimbal_pitch", "battery_percent", "target_pitch", "head_timestamp"])
        return try SessionRedaction.prepare(source: source, destination: destination, schema: schema)
    }
}
