import AeroSpatialCore
import Foundation

/// SessionArchive is the sole durable store. JSONL is exported after successful
/// flush and CRC verification. Sensor callbacks only admit bounded work.
@MainActor
final class SessionRecorder {
    enum Failure: Error { case queueFull, inactiveSession, invalidEvent }

    private final class DurableCounter: @unchecked Sendable {
        private let lock = NSLock()
        private var count: UInt64 = 0

        func increment() {
            lock.lock()
            defer { lock.unlock() }
            if count < UInt64.max { count += 1 }
        }

        var value: UInt64 {
            lock.lock()
            defer { lock.unlock() }
            return count
        }
    }

    let policy: SessionHostPolicy
    init(policy: SessionHostPolicy? = nil) {
        self.policy = policy ?? .local
    }

    private let counter = DurableCounter()
    var durableRecords: UInt64 { counter.value }

    private let admission = DispatchSemaphore(value: 512)
    private var continuation: AsyncStream<SessionRecord>.Continuation?
    private var worker: Task<Result<URL, Error>, Never>?
    private var closing = false
    private var flush: Task<Result<URL, Error>, Never>?
    private enum ArchiveFailure: Error, LocalizedError {
        case append(String, Error)
        case export(Error)

        var errorDescription: String? {
            switch self {
            case let .append(kind, error): return "Archive append (\(kind)): \(error)"
            case let .export(error): return "JSONL export: \(error)"
            }
        }
    }
    private var lastAdmittedUptime: Double?
    var onWriteFailure: ((Error) -> Void)?
    private(set) var activeURL: URL?
    private(set) var lastSavedURL: URL?

    func start() throws -> URL {
        guard continuation == nil, !closing else { throw Failure.inactiveSession }
        let base = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("AeroSpatialSessions", isDirectory: true)
        let name = "session-\(UUID().uuidString)"
        var folder = base.appendingPathComponent(name, isDirectory: true)
        try policy.require(.write, folder, explicit: true)
        // Raw camera coordinates and sensor traces must stay on this device.
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true,
            attributes: [.protectionKey: FileProtectionType.complete])
        var flags = URLResourceValues()
        flags.isExcludedFromBackup = true
        try folder.setResourceValues(flags)
        let exported = folder.appendingPathComponent("flight.jsonl")
        let archive = try SessionArchive(directory: folder)
        flush = nil
        var owner: AsyncStream<SessionRecord>.Continuation?
        let stream = AsyncStream<SessionRecord>(bufferingPolicy: .unbounded) { owner = $0 }
        guard let owner else { throw Failure.inactiveSession }
        let capacity = admission
        let reportFailure: @Sendable (Error) -> Void = { [weak self] error in
            Task { @MainActor [weak self] in
                guard let self, self.activeURL == exported, !self.closing else { return }
                self.onWriteFailure?(error)
            }
        }
        let committedRecords = counter
        worker = Task.detached(priority: .utility) {
            var firstError: Error?
            for await record in stream {
                defer { capacity.signal() }
                guard firstError == nil else { continue }
                do {
                    try await archive.append(record)
                    committedRecords.increment()
                }
                catch {
                    let issue = ArchiveFailure.append(record.kind, error)
                    firstError = issue
                    reportFailure(issue)
                }
            }
            if let firstError { return .failure(firstError) }
            do { return .success(try await archive.exportJSONL(to: exported)) }
            catch {
                let issue = ArchiveFailure.export(error)
                reportFailure(issue)
                return .failure(issue)
            }
        }
        continuation = owner
        activeURL = exported
        lastAdmittedUptime = nil
        return exported
    }

    /// A nonblocking capacity check guarantees at most 512 outstanding records.
    func write(_ record: SessionRecord) throws {
        guard let continuation, let activeURL, !closing else { throw Failure.inactiveSession }
        try policy.require(.write, activeURL, explicit: true)
        guard EventContract.accepts(record),
              lastAdmittedUptime.map({ record.uptime >= $0 }) ?? true else {
            throw Failure.invalidEvent
        }
        guard admission.wait(timeout: .now()) == .success else { throw Failure.queueFull }
        switch continuation.yield(record) {
        case .enqueued:
            lastAdmittedUptime = record.uptime
        case .dropped, .terminated:
            admission.signal()
            throw Failure.queueFull
        @unknown default:
            admission.signal()
            throw Failure.queueFull
        }
    }

    func stop(completion: @escaping @MainActor (Result<URL, Error>) -> Void) {
        guard let continuation, let worker else {
            completion(.failure(Failure.inactiveSession))
            return
        }
        closing = true
        self.continuation = nil
        continuation.finish()
        flush = Task {
            let result = await worker.value
            self.worker = nil
            self.closing = false
            self.activeURL = nil
            self.lastAdmittedUptime = nil
            if case .success(let path) = result { self.lastSavedURL = path }
            completion(result)
            return result
        }
    }

    /// Wait for both durable export and delivery of the main-actor completion.
    func waitForFlush() async throws -> URL {
        guard let flush else { throw Failure.inactiveSession }
        let result = await flush.value
        return try result.get()
    }
}
