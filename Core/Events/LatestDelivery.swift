import Foundation

/// At most one scheduled drain and one waiting sample. Invalidating the generation
/// also discards callbacks already in flight from an earlier device connection.
public final class LatestDelivery<Value: Sendable>: @unchecked Sendable {
    private let lock = NSLock()
    private var waiting: Value?
    private var scheduled = false
    private var generation: UInt64 = 0
    private var skipped: UInt64 = 0
    public init() {}

    @discardableResult public func reset() -> UInt64 {
        lock.lock()
        defer { lock.unlock() }
        waiting = nil
        scheduled = false
        generation &+= 1
        return generation
    }

    public var overwritten: UInt64 {
        lock.lock()
        defer { lock.unlock() }
        return skipped
    }

    public func offer(_ value: Value, generation token: UInt64) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        guard token == generation else { return false }
        if waiting != nil { skipped &+= 1 }
        waiting = value
        if scheduled { return false }
        scheduled = true
        return true
    }

    public func take(generation token: UInt64) -> Value? {
        lock.lock()
        defer { lock.unlock() }
        guard generation == token else { return nil }
        scheduled = false
        defer { waiting = nil }
        return waiting
    }
}
