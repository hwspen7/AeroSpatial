import Foundation
import OSLog

/// The iOS host keeps raw recordings in local, fully protected storage.
/// Embedded hosts can supply their own decision and durable audit sinks.
@MainActor
struct SessionHostPolicy {
    enum Action: String { case read, write, share, backup }
    enum Failure: LocalizedError {
        case denied
        var errorDescription: String? { "Session access denied by host policy." }
    }

    let authorize: (Action, URL) throws -> Bool
    let audit: (Action, Bool) throws -> Void

    static var local: Self {
        let log = Logger(subsystem: "com.example.aerospatial", category: "session-access")
        return Self(authorize: { action, url in
            url.isFileURL && action != .backup
        }, audit: { action, allowed in
            log.notice("Session access action=\(action.rawValue, privacy: .public) allowed=\(allowed, privacy: .public)")
        })
    }

    func require(_ action: Action, _ subject: URL, explicit: Bool) throws {
        let allowed: Bool
        do { allowed = explicit ? try authorize(action, subject) : false }
        catch {
            try audit(action, false)
            throw error
        }
        try audit(action, allowed)
        guard allowed else { throw Failure.denied }
    }
}
