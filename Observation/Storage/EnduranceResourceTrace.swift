import AeroSpatialPortableCore
import Foundation

public struct EnduranceResourceSample: Sendable {
    public enum Thermal: String, Sendable {
        case nominal, fair, serious, critical
    }

    public let thermal: Thermal
    public let batteryPercent: Double
    public let charging: Bool
    public let residentBytes: UInt64
    public let freeBytes: UInt64
    public let durableRecords: UInt64

    public init(thermal: Thermal, batteryPercent: Double, charging: Bool,
                residentBytes: UInt64, freeBytes: UInt64, durableRecords: UInt64) throws {
        guard (0...100).contains(batteryPercent), (10_486...68_719_476_736).contains(residentBytes),
              freeBytes <= 1 << 52, durableRecords <= 1 << 52 else {
            throw EnduranceResourceTrace.Failure.invalidObservation
        }
        self.thermal = thermal
        self.batteryPercent = batteryPercent
        self.charging = charging
        self.residentBytes = residentBytes
        self.freeBytes = freeBytes
        self.durableRecords = durableRecords
    }
}

/// Explicitly owned, bounded local trace. Access from a single actor.
/// Records are evidence inputs, not qualification or independent attestations.
public final class EnduranceResourceTrace {
    public enum Source: String { case iosProcess = "ios-process", simulator }
    public enum Event {
        case start, background, foreground, stop, sample(EnduranceResourceSample)
    }
    public enum Failure: Error { case invalidObservation, exhausted, invalidState }

    private var handle: FileHandle?
    private let source: Source
    private let limit: Int
    private var rows = 0
    private var previous: UInt64 = 0
    private var previousRecords: UInt64 = 0

    public init(at path: URL, source: Source, maximumRows: Int = 240) throws {
        guard path.isFileURL, (2...10_000).contains(maximumRows) else { throw Failure.invalidObservation }
#if os(iOS)
        try Data().write(to: path, options: [.withoutOverwriting, .completeFileProtectionUntilFirstUserAuthentication])
#else
        try Data().write(to: path, options: .withoutOverwriting)
#endif
        self.handle = try FileHandle(forWritingTo: path)
        self.source = source
        self.limit = maximumRows
    }

    deinit { try? handle?.close() }

    public func append(_ event: Event, elapsedNanoseconds: UInt64) throws {
        guard let handle, elapsedNanoseconds > previous, elapsedNanoseconds < 1 << 63 else {
            throw Failure.invalidState
        }
        guard rows < limit else { throw Failure.exhausted }
        var data: [String: Any] = ["schema": "aerospatial.iphone-resource-trace/1",
                                  "time_ns": String(elapsedNanoseconds), "source": source.rawValue]
        var count = previousRecords
        switch event {
        case .start:
            guard rows == 0 else { throw Failure.invalidState }
            data["event"] = "start"
        case .background: data["event"] = "background"
        case .foreground: data["event"] = "foreground"
        case .stop: data["event"] = "stop"
        case let .sample(sample):
            guard sample.durableRecords >= previousRecords else { throw Failure.invalidObservation }
            data["event"] = "sample"
            data["thermal_state"] = sample.thermal.rawValue
            data["battery_percent"] = sample.batteryPercent
            data["charging"] = sample.charging
            data["rss_mib"] = Double(sample.residentBytes) / 1_048_576
            data["free_bytes"] = sample.freeBytes
            data["durable_records"] = sample.durableRecords
            count = sample.durableRecords
        }
        guard rows > 0 || data["event"] as? String == "start" else { throw Failure.invalidState }
        var line = try JSONSerialization.data(withJSONObject: data, options: .sortedKeys)
        line.append(10)
        do {
            try handle.write(contentsOf: line)
            try handle.synchronize()
        } catch {
            try? handle.close()
            self.handle = nil
            throw error
        }
        previous = elapsedNanoseconds
        previousRecords = count
        rows += 1
        if case .stop = event {
            self.handle = nil
            try handle.close()
        }
    }

    public func finish(elapsedNanoseconds: UInt64) throws {
        try append(.stop, elapsedNanoseconds: elapsedNanoseconds)
    }
}
