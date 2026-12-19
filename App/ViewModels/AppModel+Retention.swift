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
            try recorder.policy.require(.read, root, explicit: true)
            retentionPlan = try SessionRetention.preview(root: root, keep: retentionKeep,
                                                         protected: retentionProtected)
            if retentionPlan?.names.isEmpty == true { show("No finished recordings selected for archiving.") }
        } catch {
            show("Could not preview recordings: \(error.localizedDescription)")
        }
    }

    func confirmRecordingRetention() {
        guard !recording, !savingRecording, !applyingRetention, let plan = retentionPlan,
              let root = retentionRoot, !plan.names.isEmpty else { return }
        retentionPlan = nil
        let protected = retentionProtected
        let destination = retentionBackupFolder
        do {
            for name in plan.names {
                let subject = root.appendingPathComponent(name, isDirectory: true)
                try recorder.policy.require(.read, subject, explicit: true)
                try recorder.policy.require(.backup, subject, explicit: true)
                try recorder.policy.require(.write, subject, explicit: true)
            }
            try recorder.policy.require(.write, destination ?? root, explicit: true)
        } catch {
            show("Retention denied: \(error.localizedDescription)")
            return
        }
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
        do {
            try recorder.policy.require(.read, destination ?? root, explicit: true)
            try recorder.policy.require(.write, root, explicit: true)
        } catch {
            show("Restore denied: \(error.localizedDescription)")
            return
        }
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
