import AeroSpatialCore
import Foundation
import XCTest
@testable import AeroSpatial

final class AppRetentionIntegrationTests: XCTestCase {
    @MainActor
    func testModelPreviewConfirmationAndRestoreUseRealDurableArchives() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let original = root.appendingPathComponent("session-\(UUID().uuidString)")
        let archive = try SessionArchive(directory: original)
        try await archive.append(SessionRecord(uptime: 1, kind: "range", source: "test"))
        let path = try await archive.exportJSONL(to: original.appendingPathComponent("flight.jsonl"))
        let initial = try Data(contentsOf: path)

        let model = AppModel()
        model.retentionDirectoryOverride = root
        model.retentionKeep = 0
        model.confirmRecordingRetention()
        XCTAssertTrue(FileManager.default.fileExists(atPath: path.path))
        model.recording = true
        model.previewRecordingRetention()
        XCTAssertNil(model.retentionPlan)
        model.recording = false

        model.previewRecordingRetention()
        XCTAssertEqual(model.retentionPlan?.names, [original.lastPathComponent])
        XCTAssertEqual(try Data(contentsOf: path), initial)
        model.confirmRecordingRetention()
        let applying = try XCTUnwrap(model.retentionTask)
        await applying.value
        XCTAssertFalse(model.applyingRetention)
        XCTAssertFalse(FileManager.default.fileExists(atPath: original.path))

        model.restoreNewestRecordingBackup()
        let restoring = try XCTUnwrap(model.retentionTask)
        await restoring.value
        let restored = try XCTUnwrap(model.latestSession)
        XCTAssertEqual(try Data(contentsOf: restored), initial)
    }

    @MainActor
    func testHostDeniedBackupCannotArchiveOrRemoveOriginal() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let original = root.appendingPathComponent("session-\(UUID().uuidString)")
        let archive = try SessionArchive(directory: original)
        try await archive.append(SessionRecord(uptime: 1, kind: "range", source: "test"))
        let path = try await archive.exportJSONL(to: original.appendingPathComponent("flight.jsonl"))
        var denied: [SessionHostPolicy.Action] = []
        let model = AppModel(recordingPolicy: SessionHostPolicy(authorize: { action, _ in
            action != .backup
        }, audit: { action, allowed in
            if !allowed { denied.append(action) }
        }))
        model.retentionDirectoryOverride = root
        model.retentionKeep = 0
        model.previewRecordingRetention()
        XCTAssertEqual(model.retentionPlan?.names, [original.lastPathComponent])
        model.confirmRecordingRetention()
        XCTAssertEqual(denied, [.backup])
        XCTAssertNil(model.retentionTask)
        XCTAssertTrue(FileManager.default.fileExists(atPath: path.path))
    }
}
