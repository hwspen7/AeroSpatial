import Foundation

public enum StreamFreshness: String, Sendable, Equatable {
    case missing
    case fresh
    case stale
}

public enum SampleVerdict: String, Sendable, Equatable {
    case accepted
    case invalid
    case outOfOrder
    case futureTimestamp
}

public struct StreamStatistics: Equatable, Sendable {
    public let accepted: Int
    public let rejected: Int
    public let observedGaps: Int
    public let lastUptime: Double?
    public let freshness: StreamFreshness
}

public struct MonotonicStreamMonitor: Sendable {
    private var accepted = 0
    private var rejected = 0
    private var gaps = 0
    private var last: Double?

    public init() {}

    public mutating func observe(timestamp: Double, now: Double,
                          valid: Bool, gapThreshold: Double) -> SampleVerdict {
        guard valid, timestamp.isFinite, now.isFinite, timestamp >= 0,
              gapThreshold.isFinite, gapThreshold > 0 else {
            rejected += 1
            return .invalid
        }
        guard timestamp <= now + 0.05 else {
            rejected += 1
            return .futureTimestamp
        }
        guard last.map({ timestamp > $0 }) ?? true else {
            rejected += 1
            return .outOfOrder
        }
        if let last, timestamp - last > gapThreshold { gaps += 1 }
        self.last = timestamp
        accepted += 1
        return .accepted
    }

    public func snapshot(now: Double, staleAfter: Double) -> StreamStatistics {
        let status: StreamFreshness
        if let last, now.isFinite, now >= last,
           staleAfter.isFinite, staleAfter > 0 {
            status = now - last <= staleAfter ? .fresh : .stale
        } else {
            status = .missing
        }
        return StreamStatistics(accepted: accepted, rejected: rejected,
                                observedGaps: gaps, lastUptime: last, freshness: status)
    }
}
