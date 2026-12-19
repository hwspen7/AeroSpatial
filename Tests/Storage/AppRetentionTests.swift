import Foundation
import XCTest
@testable import AeroSpatialPortableCore

final class AppRetentionTests: XCTestCase {
    func testPreviewExcludesActiveAndRequiresUnchangedPlan() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let old = try await session(root)
        let active = try await session(root)
        let plan = try SessionRetention.preview(root: root, keep: 0, protected: [active])
        XCTAssertEqual(plan.names, [old.lastPathComponent])
        XCTAssertTrue(FileManager.default.fileExists(atPath: old.path))
        XCTAssertThrowsError(try SessionRetention.apply(plan, protected: [old, active]))
        let copies = try SessionRetention.apply(plan, protected: [active])
        XCTAssertEqual(copies.count, 1)
        XCTAssertFalse(FileManager.default.fileExists(atPath: old.path))
        XCTAssertTrue(FileManager.default.fileExists(atPath: active.path))
        XCTAssertTrue(FileManager.default.fileExists(atPath: copies[0].appendingPathComponent("flight.jsonl").path))
        XCTAssertThrowsError(try SessionRetention.apply(plan, protected: [active]))
        let restored = try SessionRetention.restoreLatest(root: root)
        XCTAssertEqual(try Data(contentsOf: restored),
                       try Data(contentsOf: copies[0].appendingPathComponent("flight.jsonl")))
        XCTAssertTrue(FileManager.default.fileExists(atPath: copies[0].path))
    }

    func testProtectedSessionMatchesThroughAncestorAliasInBothDirections() async throws {
        let manager = FileManager.default
        let workspace = manager.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let actual = workspace.appendingPathComponent("actual", isDirectory: true)
        let alias = workspace.appendingPathComponent("alias", isDirectory: true)
        let root = actual.appendingPathComponent("sessions", isDirectory: true)
        let aliasRoot = alias.appendingPathComponent("sessions", isDirectory: true)
        defer { try? manager.removeItem(at: workspace) }
        let old = try await session(root)
        let active = try await session(root)
        try manager.createSymbolicLink(at: alias, withDestinationURL: actual)
        let aliasActive = aliasRoot.appendingPathComponent(active.lastPathComponent, isDirectory: true)
        let aliasOld = aliasRoot.appendingPathComponent(old.lastPathComponent, isDirectory: true)
        let candidate = try SessionRetention.preview(root: root, keep: 0, protected: [aliasActive])
        let throughAlias = try SessionRetention.preview(root: aliasRoot, keep: 0, protected: [active])
        XCTAssertEqual(candidate.names, [old.lastPathComponent])
        XCTAssertEqual(throughAlias.names, candidate.names)
        XCTAssertThrowsError(try SessionRetention.apply(candidate, protected: [aliasOld, active])) { error in
            guard let failure = error as? SessionRetention.Failure, case .stalePlan = failure else {
                return XCTFail("Unexpected error: \(error)")
            }
        }
        XCTAssertTrue(manager.fileExists(atPath: old.path))
        XCTAssertTrue(manager.fileExists(atPath: active.path))
    }

    func testDiskFullAndInterruptedPublicationLeaveSourceAndRestartCanRetry() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let old = try await session(root)
        let plan = try SessionRetention.preview(root: root, keep: 0, protected: [])
        for boundary in [SessionRetention.Boundary.beforeCopy, .beforeRetire] {
            XCTAssertThrowsError(try SessionRetention.apply(plan, protected: [], checkpoint: {
                if $0 == boundary { throw POSIXError(.ENOSPC) }
            }))
            XCTAssertTrue(FileManager.default.fileExists(atPath: old.path))
        }
        let reopened = try SessionRetention.preview(root: root, keep: 0, protected: [])
        XCTAssertEqual(reopened.names, plan.names)
        XCTAssertEqual(try SessionRetention.apply(reopened, protected: []).count, 1)
    }

    func testCorruptOrUnwritableBackupDoesNotRetireSource() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let old = try await session(root)
        let plan = try SessionRetention.preview(root: root, keep: 0, protected: [])
        XCTAssertThrowsError(try SessionRetention.apply(plan, protected: [], checkpoint: { _ in
            throw POSIXError(.EACCES)
        }))
        let segment = old.appendingPathComponent("segment-00000000.bin")
        try Data(repeating: 0, count: 20).write(to: segment)
        let corrupt = try SessionRetention.preview(root: root, keep: 0, protected: [])
        XCTAssertThrowsError(try SessionRetention.apply(corrupt, protected: []))
        XCTAssertTrue(FileManager.default.fileExists(atPath: segment.path))
    }

    func testSeparateBackupRoundTripAndUnsafeDestinationFailsClosed() async throws {
        let workspace = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let root = workspace.appendingPathComponent("sessions")
        let destination = workspace.appendingPathComponent("separate")
        defer { try? FileManager.default.removeItem(at: workspace) }
        let old = try await session(root)
        try FileManager.default.createDirectory(at: destination, withIntermediateDirectories: false)
        let plan = try SessionRetention.preview(root: root, keep: 0, protected: [])
        XCTAssertThrowsError(try SessionRetention.apply(plan, protected: [], backupFolder: old))
        XCTAssertTrue(FileManager.default.fileExists(atPath: old.path))
        let backup = try XCTUnwrap(SessionRetention.apply(plan, protected: [], backupFolder: destination).first)
        XCTAssertFalse(FileManager.default.fileExists(atPath: old.path))
        XCTAssertEqual(backup.deletingLastPathComponent().standardizedFileURL.path,
                       destination.standardizedFileURL.path)
        let reopened = try SessionRetention.restoreLatest(root: root, backupFolder: destination)
        XCTAssertEqual(try Data(contentsOf: reopened),
                       try Data(contentsOf: backup.appendingPathComponent("flight.jsonl")))
    }

    private func session(_ root: URL) async throws -> URL {
        let folder = root.appendingPathComponent("session-\(UUID().uuidString)")
        let archive = try SessionArchive(directory: folder)
        try await archive.append(SessionRecord(uptime: 1, kind: "range", source: "test"))
        _ = try await archive.exportJSONL(to: folder.appendingPathComponent("flight.jsonl"))
        return folder
    }
}
