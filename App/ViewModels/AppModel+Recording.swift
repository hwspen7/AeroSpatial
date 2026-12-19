import Foundation
import AeroSpatialCore

@MainActor
extension AppModel {
    func announceDirection() {
        calculateRelativePosition()
        guard let position = relativePosition else {
            show("Location, phone heading and valid aircraft GPS are required for a direction cue.")
            return
        }
        audio.announcePosition(position)
        if !audioEnabled { show("Enable voice cues before speaking a direction.") }
    }

    func markCameraLocation() {
        let now = ProcessInfo.processInfo.systemUptime
        guard recording, aircraft.connected, let point = aircraft.position,
              now >= aircraft.uptime, now - aircraft.uptime <= 2 else {
            show("Start recording and obtain fresh aircraft GPS before marking a camera location.")
            return
        }
        log("spatial_marker", source: "app", fields: [
            "latitude": point.latitude, "longitude": point.longitude,
            "aircraft_uptime": aircraft.uptime],
            note: "Aircraft GPS position only. Not the location of the camera target.")
        show("Camera position marked in the local session recording.")
    }

    func startRecording() {
        guard !recording, !savingRecording, !applyingRetention else { return }
        do {
            let path = try recorder.start()
            shareableSession = nil
            latestSession = nil
            recording = true
            log("session_start", source: "app", note: mode.rawValue)
            show("Recording to \(path.lastPathComponent)")
        } catch {
            show("Recording failed: \(error.localizedDescription)")
        }
    }

    func stopRecording() {
        guard recording else { return }
        finishRecording(failure: nil)
    }

    func finishRecording(failure: Error?) {
        guard recording else { return }
        recording = false
        savingRecording = true
        var issue = failure
        if issue == nil {
            do {
                try recorder.write(SessionRecord(uptime: ProcessInfo.processInfo.systemUptime,
                                                 kind: "session_end", source: "app"))
            } catch { issue = error }
        }
        let interruption = issue?.localizedDescription
        recorder.stop { [weak self] outcome in
            guard let self else { return }
            self.savingRecording = false
            switch outcome {
            case .success(let url):
                self.latestSession = url
                self.shareableSession = nil
                if let interruption {
                    self.show("Incomplete session saved: \(interruption)")
                } else {
                    self.show("Session saved. Export the JSONL log from the app.")
                }
            case .failure(let error):
                self.show("Recording flush failed: \(error.localizedDescription)")
            }
        }
    }

    func prepareSafeExport() {
        guard !recording, let source = latestSession else {
            show("Finish recording before preparing a privacy-reduced export.")
            return
        }
        do {
            try recorder.policy.require(.read, source, explicit: true)
            try recorder.policy.require(.share, source, explicit: true)
        } catch {
            shareableSession = nil
            show("Privacy export rejected: \(error.localizedDescription)")
            return
        }
        let destination = source.deletingLastPathComponent()
            .appendingPathComponent("shared-\(UUID().uuidString).jsonl")
        shareableSession = nil
        Task { [weak self] in
            let result = await Task.detached(priority: .utility) {
                Result { try SessionPrivacyExport.prepare(source: source, destination: destination) }
            }.value
            guard let self, self.latestSession == source, !self.recording else { return }
            switch result {
            case .success:
                self.shareableSession = destination
                self.show("Privacy-reduced export prepared. Review it before sharing.")
            case .failure(let error):
                self.show("Privacy export rejected: \(error.localizedDescription)")
            }
        }
    }

    func log(_ kind: String, source: String,
             fields: [String: Double] = [:], note: String? = nil) {
        guard recording else { return }
        let record = SessionRecord(uptime: ProcessInfo.processInfo.systemUptime,
                                   kind: kind, source: source, fields: fields, note: note)
        do { try recorder.write(record) }
        catch {
            finishRecording(failure: error)
            show("Recording halted after write failure: \(error.localizedDescription)")
        }
    }

    func show(_ status: String) { message = status }
}

