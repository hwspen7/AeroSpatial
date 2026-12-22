import Foundation

/// Bounded FIFO for essential device state changes. A full queue invalidates
/// its entire generation until the owner explicitly reconnects.
public final class CallbackBatch<Event: Sendable>: @unchecked Sendable {
    private let lock = NSLock()
    private let capacity: Int
    private var values: [Event] = []
    private var failed = false
    private var generation: UInt64 = 0
    private var dropped: UInt64 = 0

    public init(capacity: Int = 64) { self.capacity = min(512, max(1, capacity)) }

    public var lossCount: UInt64 {
        lock.lock()
        defer { lock.unlock() }
        return dropped
    }

    public var healthy: Bool {
        lock.lock()
        defer { lock.unlock() }
        return !failed
    }

    public func reset() {
        lock.lock()
        defer { lock.unlock() }
        generation &+= 1
        values.removeAll(keepingCapacity: true)
        failed = false
    }

    /// A non-nil token elects the caller to schedule exactly one drain.
    public func offer(_ value: Event) -> UInt64? {
        lock.lock()
        defer { lock.unlock() }
        guard !failed, values.count < capacity else {
            dropped &+= UInt64(values.count + 1)
            values.removeAll(keepingCapacity: true)
            failed = true
            return nil
        }
        values.append(value)
        return values.count == 1 ? generation : nil
    }

    /// Nil marks an overflow. An obsolete drain cannot consume a new batch.
    public func drain(_ token: UInt64) -> [Event]? {
        lock.lock()
        defer { lock.unlock() }
        guard token == generation else { return [] }
        guard !failed else { return nil }
        defer { values = [] }
        return values
    }
}
