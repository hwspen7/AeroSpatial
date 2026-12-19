import AeroSpatialCore
import Foundation

@MainActor
extension AppModel {
    private var retentionRoot: URL? {
        if let retentionDirectoryOverride { return retentionDirectoryOverride }
        return FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first?
            .appendingPathComponent("AeroSpatialSessions", isDirectory: true)
    }

    private var retentionProtected: [URL] {
        [recorder.activeURL, latestSession, shareableSession].compactMap { $0?.deletingLastPathComponent() }
    }

    func previewRecordingRetention() {
        guard !recording, !savingRecording, !applyingRetention, let root = retentionRoot else { return }
        retentionPlan = nil
        do {
            retentionPlan = try SessionRetention.preview(root: root, keep: retentionKeep,
                                                         protected: retentionProtected)
            if retentionPlan?.names.isEmpty == true { show("No finished recordings selected for archiving.") }
        } catch {
            show("Could not preview recordings: \(error.localizedDescription)")
        }
    }

    func confirmRecordingRetention() {
        guard !recording, !savingRecording, !applyingRetention, let plan = retentionPlan,
              !plan.names.isEmpty else { return }
        retentionPlan = nil
        let protected = retentionProtected
        let destination = retentionBackupFolder
        applyingRetention = true
        retentionTask = Task { [weak self] in
            let result = await Task.detached(priority: .utility) {
                Result {
                    let access = destination?.startAccessingSecurityScopedResource() == true
                    defer { if access { destination?.stopAccessingSecurityScopedResource() } }
                    if destination != nil && !access { throw CocoaError(.fileWriteNoPermission) }
                    return try SessionRetention.apply(plan, protected: protected, backupFolder: destination)
                }
            }.value
            guard let self else { return }
            applyingRetention = false
            switch result {
            case .success(let backups):
                show("Archived \(backups.count) recordings into verified backups.")
            case .failure(let error):
                show("Retention stopped: \(error.localizedDescription). Inspect local verified backups before retrying.")
            }
        }
    }
    func restoreNewestRecordingBackup() {
        guard !recording, !savingRecording, !applyingRetention, let root = retentionRoot else { return }
        retentionPlan = nil
        let destination = retentionBackupFolder
        applyingRetention = true
        retentionTask = Task { [weak self] in
            let result = await Task.detached(priority: .utility) {
                Result {
                    let access = destination?.startAccessingSecurityScopedResource() == true
                    defer { if access { destination?.stopAccessingSecurityScopedResource() } }
                    if destination != nil && !access { throw CocoaError(.fileReadNoPermission) }
                    return try SessionRetention.restoreLatest(root: root, backupFolder: destination)
                }
            }.value
            guard let self else { return }
            applyingRetention = false
            switch result {
            case .success(let archive):
                latestSession = archive
                shareableSession = nil
                show("Restored a verified backup. The backup was preserved.")
            case .failure(let error):
                show("Restore rejected: \(error.localizedDescription)")
            }
        }
    }
}
