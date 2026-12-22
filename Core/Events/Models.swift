import Foundation

public struct GeoPoint: Codable, Equatable, Sendable {
    public var latitude: Double
    public var longitude: Double

    public init(latitude: Double, longitude: Double) {
        self.latitude = latitude
        self.longitude = longitude
    }

    public var isValid: Bool {
        latitude.isFinite && longitude.isFinite && abs(latitude) <= 90 && abs(longitude) <= 180
    }
}

public struct SessionRecord: Codable, Equatable, Sendable {
    public var wallTime: Date
    public var uptime: TimeInterval
    public var kind: String
    public var source: String
    public var fields: [String: Double]
    public var note: String?
    public var schemaVersion: Int?
    public var sessionId: String?
    public var sequence: Int?

    public init(wallTime: Date = Date(), uptime: TimeInterval, kind: String, source: String,
                fields: [String: Double] = [:], note: String? = nil,
                schemaVersion: Int? = nil, sessionId: String? = nil, sequence: Int? = nil) {
        self.wallTime = wallTime
        self.uptime = uptime
        self.kind = kind
        self.source = source
        self.fields = fields
        self.note = note
        self.schemaVersion = schemaVersion
        self.sessionId = sessionId
        self.sequence = sequence
    }
}
