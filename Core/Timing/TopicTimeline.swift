import Foundation

/// Metadata-only normalized timestamp; the caller must explicitly translate clock domains.
/// Retaining a video frame or other large payload here would defeat the bus memory bounds.
public struct TopicTimelinePoint<Stream: SpatialTopicIdentifier>: Sendable, Equatable {
    public let stream: Stream
    public let sequence: UInt64
    public let alignedNanoseconds: UInt64
    public let uncertaintyNanoseconds: UInt64
    public let sourceClockDomain: UInt32
    public let quality: SpatialQuality
    public let traceID: UInt64

    public init?(event: TopicEvent<Stream>, alignedNanoseconds: UInt64,
                 uncertaintyNanoseconds: UInt64) {
        guard event.sequence > 0, event.clockDomain > 0,
              event.quality.contains(.valid) else { return nil }
        self.stream = event.stream
        self.sequence = event.sequence
        self.alignedNanoseconds = alignedNanoseconds
        self.uncertaintyNanoseconds = uncertaintyNanoseconds
        self.sourceClockDomain = event.clockDomain
        self.quality = event.quality
        self.traceID = event.traceID
    }
}

public struct TopicTimelineAlignment<Stream: SpatialTopicIdentifier>: Sendable, Equatable {
    public let referenceNanoseconds: UInt64
    public let observations: [Stream: TopicTimelinePoint<Stream>]
    public let maximumObservedSkewNanoseconds: UInt64
}

/// Bounded, metadata-only nearest-neighbor alignment on an explicitly unified clock.
/// No interpolation and no control output. A source clock domain is never silently remapped.
public struct TopicTimeline<Stream: SpatialTopicIdentifier>: Sendable {
    public let capacityPerStream: Int
    private var buffers: [Stream: TimestampRing<TopicTimelinePoint<Stream>>] = [:]
    public private(set) var rejected: UInt64 = 0

    public init(capacityPerStream: Int = 128) {
        self.capacityPerStream = max(2, min(4096, capacityPerStream))
    }

    @discardableResult
    public mutating func append(_ point: TopicTimelinePoint<Stream>) -> Bool {
        if let previous = buffers[point.stream]?.latest,
           (point.sequence <= previous.sequence || point.alignedNanoseconds < previous.alignedNanoseconds) {
            rejected += 1
            return false
        }
        if buffers[point.stream] == nil {
            buffers[point.stream] = TimestampRing(capacity: capacityPerStream)
        }
        buffers[point.stream]!.append(point)
        return true
    }

    public func aligned(at reference: UInt64, requiring streams: [Stream],
                        maximumSkewNanoseconds: UInt64,
                        maximumClockUncertaintyNanoseconds: UInt64) -> TopicTimelineAlignment<Stream>? {
        guard !streams.isEmpty, Set(streams).count == streams.count else { return nil }
        var result: [Stream: TopicTimelinePoint<Stream>] = [:]
        var observedMaximum: UInt64 = 0
        for stream in streams {
            guard let buffer = buffers[stream], buffer.count > 0,
                  let nearest = Self.nearest(in: buffer, at: reference) else { return nil }
            let skew = Self.distance(nearest.alignedNanoseconds, reference)
            guard nearest.quality.contains(.valid),
                  !nearest.quality.contains(.stale),
                  nearest.uncertaintyNanoseconds <= maximumClockUncertaintyNanoseconds,
                  skew <= maximumSkewNanoseconds,
                  nearest.uncertaintyNanoseconds <= maximumSkewNanoseconds - skew else {
                return nil
            }
            result[stream] = nearest
            observedMaximum = max(observedMaximum, skew)
        }
        return TopicTimelineAlignment<Stream>(referenceNanoseconds: reference, observations: result,
                                 maximumObservedSkewNanoseconds: observedMaximum)
    }

    private static func nearest(in buffer: TimestampRing<TopicTimelinePoint<Stream>>, at time: UInt64)
        -> TopicTimelinePoint<Stream>? {
        var lo = 0
        var hi = buffer.count
        while lo < hi {
            let mid = lo + (hi - lo) / 2
            if buffer[mid].alignedNanoseconds < time { lo = mid + 1 } else { hi = mid }
        }
        if lo == 0 { return buffer[0] }
        if lo == buffer.count { return buffer[lo - 1] }
        let before = buffer[lo - 1]
        let after = buffer[lo]
        return distance(before.alignedNanoseconds, time) <= distance(after.alignedNanoseconds, time)
            ? before : after
    }

    private static func distance(_ lhs: UInt64, _ rhs: UInt64) -> UInt64 {
        lhs >= rhs ? lhs - rhs : rhs - lhs
    }
}
