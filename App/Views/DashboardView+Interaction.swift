import SwiftUI
import UniformTypeIdentifiers
import AeroSpatialCore

extension DashboardView {
    var controlCard: some View {
        card("Gimbal assistance", icon: "viewfinder") {
            HStack {
                Label(model.armed ? "ARMED" : "DISARMED",
                      systemImage: model.armed ? "dot.radiowaves.left.and.right" : "hand.raised")
                    .font(.subheadline.bold())
                    .foregroundStyle(model.armed ? .orange : .secondary)
                Spacer()
                Text(model.lastDecision.rawValue).font(.caption).foregroundStyle(.secondary)
            }
            Button("Calibrate center") { model.calibrate() }
                .buttonStyle(.bordered)
            HStack {
                Button("Enable gimbal") {
                    if model.mode == .dji { confirmLiveArm = true }
                    else { model.arm() }
                }
                .buttonStyle(.borderedProminent)
                .disabled(model.armed || !model.calibrated || !model.aircraft.connected ||
                          (model.mode == .dji && (!model.liveBenchEnabled || !model.adapter.pitchAuthorized)))
                Button("STOP", role: .destructive) { model.disarm() }
                    .buttonStyle(.bordered)
                    .disabled(!model.armed)
            }
            Toggle("Invert head pitch", isOn: $model.invertedPitch)
            HStack {
                Text("Sensitivity")
                Slider(value: $model.gain, in: 0.25...1.5)
                Text(String(format: "%.2f", model.gain)).monospacedDigit().frame(width: 44)
            }
            Text("Pitch only. Limits −85° to 0°, maximum software slew 20°/s, stale-data watchdog 400 ms. Real aircraft acceptance is hardware-dependent.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }

    var awarenessCard: some View {
        card("Spatial awareness", icon: "location.north.line") {
            HStack {
                metric("Distance", model.relativePosition.map { String(format: "%.0f m", $0.distanceMeters) } ?? "—")
                metric("Direction", model.relativePosition.map {
                    DirectionCue.label(relativeBearing: $0.relativeBearingDegrees)
                } ?? "—")
                metric("Heading", model.phoneHeading.map { String(format: "%.0f°", $0) } ?? "—")
            }
            Text("Direction is relative to the phone compass. This is not head-locked 3D audio or a replacement for visual observation.")
                .font(.caption).foregroundStyle(.secondary)
            Button("Enable pilot location") { model.enableLocation() }
            TextField("Ear height above takeoff plane (m, optional)", text: $model.measuredHeight)
                .textFieldStyle(.roundedBorder)
                .autocorrectionDisabled()
            Button("Calibrate head-relative direction") { model.calibrateSpatialAudio() }
                .disabled(model.head == nil || model.phoneHeading == nil)
            if let cue = model.headRelativeCue {
                Text("Head-relative preview: \(cue.approximateDirection), pan \(cue.stereoPan, specifier: "%.2f")")
                    .font(.caption).foregroundStyle(.secondary)
            }
            Button("Play directional headphone cue") { model.previewBeacon() }
                .disabled(model.headRelativeCue == nil)
            Text("Align phone and head forward and level. Leave height empty for horizontal audio. For elevation, enter measured ear height relative to takeoff, recalibrate, and stay stationary with head level.")
                .font(.caption).foregroundStyle(.secondary)
                .buttonStyle(.bordered)
            Button("Mark camera position in recording") { model.markCameraLocation() }
                .disabled(!model.recording || !model.aircraft.connected)
            Text("A marker stores the aircraft GPS coordinate, not a geolocated object.")
                .font(.caption).foregroundStyle(.secondary)
            Toggle("Voice announcements", isOn: $model.audioEnabled)
            Button("Speak approximate drone direction") { model.announceDirection() }
                .disabled(model.relativePosition == nil)
        }
    }

    var diagnosticsCard: some View {
        card("Diagnostics & safety", icon: "checkmark.shield") {
            Text("Adapter: \(model.capabilities.deviceIdentifier)")
                .font(.subheadline)
            if let head = model.headStreamQuality, let aircraft = model.aircraftStreamQuality {
                HStack(spacing: 12) {
                    metric("Head stream", head.freshness.rawValue.capitalized)
                    metric("Aircraft stream", aircraft.freshness.rawValue.capitalized)
                }
                Text("Head: \(head.accepted) accepted, \(head.rejected) rejected, \(head.observedGaps) gaps. " +
                     "Aircraft: \(aircraft.accepted) accepted, \(aircraft.rejected) rejected, \(aircraft.observedGaps) gaps.")
                    .font(.caption).foregroundStyle(.secondary)
            }
            if let clock = model.controlCadence?.diagnostic() {
                if clock.samples > 0 {
                    Text("Control delivery p95 (upper bound): \(Double(clock.p95UpperNanoseconds) / 1_000_000, specifier: "%.2f") ms; \(clock.missed) coalesced ticks")
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            if let latency = model.controlLatency?.report(), latency.samples > 0 {
                Text("Control-loop p95 (bucket bound): \(Double(latency.p95_upper_ns) / 1_000_000, specifier: "%.2f") ms, \(latency.breaches) over budget")
                    .font(.caption).foregroundStyle(.secondary)
            }
            if let ingress = model.ingressPublisher?.snapshot() {
                Text("Sensor ingress: \(ingress.published) published, " +
                     "\(ingress.rejected) queue rejects, \(ingress.nativeRejected) bus rejects")
                    .font(.caption).foregroundStyle(.secondary)
            }
            if let video = model.videoPacketPublisher?.snapshot() {
                Toggle("Capture private grayscale clip (256 MiB limit)", isOn: $model.captureLuma)
                    .disabled(!model.aircraft.connected)
                if !model.captureLuma, let url = model.clipURL {
                    ShareLink("Export grayscale video with host receipt times", item: url)
                }
                Toggle("Classify video locally", isOn: $model.classifyVideo)
                    .disabled(!model.aircraft.connected)
                let analysis = model.perception.snapshot()
                if analysis.quarantined {
                    Text("Classification paused after three consecutive inference failures.")
                    Button("Reset classifier") { model.perception.resetHealth() }
                }
                if let label = analysis.latest {
                    Text("Scene estimate: \(label.label) · \(label.confidence, specifier: "%.2f")")
                }
                Text("Vision: \(analysis.completed) published, \(analysis.skipped) skipped, \(analysis.failed) failed")
                    .font(.caption).foregroundStyle(.secondary)
                Text("H.264 chunks: \(video.queued) queued, \(video.overwritten) overwritten, \(video.rejected) rejected, \(video.expired) expired, \(video.forwarded) NAL units, \(video.accessUnits) access units")
                Text("Video queue p95: \(Double(video.queueP95Nanoseconds) / 1_000_000, specifier: "%.2f") ms; processing p95: \(Double(video.processingP95Nanoseconds) / 1_000_000, specifier: "%.2f") ms")
                    .font(.caption).foregroundStyle(.secondary)
                let decoder = model.videoDecoder.snapshot()
                Text("Video decode: \(decoder.submitted) submitted, \(decoder.decoded) decoded, \(decoder.rejected) failed, \(decoder.queueDropped) queued drops")
                    .font(.caption).foregroundStyle(.secondary)
                let frames = model.decodedFrameEvidence.snapshot()
                Text("Decoded frame evidence: \(frames.accepted) accepted, \(frames.invalid) invalid, \(frames.outOfOrder) out of order, \(frames.stale) stale")
                    .font(.caption).foregroundStyle(.secondary)
                if frames.accepted > 0 {
                    Text("Decoded resolution: \(frames.width)×\(frames.height); maximum host receipt-to-decode age: \(Double(frames.maximumReceiptToDecodeNanoseconds) / 1_000_000, specifier: "%.1f") ms (not camera latency)")
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            Text("Device thermal level: \(ProcessInfo.processInfo.thermalState.rawValue)")
                .font(.caption).foregroundStyle(.secondary)
            Button(model.phoneClockCaptureActive ? "Stop iPhone capture clock" : "Record iPhone capture clock") {
                model.togglePhoneClockCapture()
            }
            .buttonStyle(.bordered)
            if let clip = model.phoneClockCaptureURL {
                ShareLink(item: clip) {
                    Label("Share protected iPhone clock clip", systemImage: "square.and.arrow.up")
                }
            }
            Button("Prepare device diagnostic summary") { model.prepareDeviceDiagnosticSummary() }
                .buttonStyle(.bordered)
            Button(model.studioDiagnosticsEnabled ? "Stop Studio console diagnostics" : "Start Studio console diagnostics") {
                model.toggleStudioDiagnostics()
            }
            .buttonStyle(.bordered)
            if let report = model.deviceDiagnosticsURL {
                ShareLink(item: report) {
                    Label("Share diagnostic summary", systemImage: "square.and.arrow.up")
                }
                Text("Summary contains counters and device state only, not GPS, media, or the DJI app key.")
                    .font(.caption).foregroundStyle(.secondary)
            }
            Label(model.commandGate.pending == nil ? "No command in flight" : "Awaiting gimbal callback",
                  systemImage: model.commandGate.pending == nil ? "checkmark.shield" : "clock.arrow.circlepath")
                .font(.caption).foregroundStyle(.secondary)
            Text(model.mode == .simulation ?
                 "Simulator capability profile is active." :
                 "Live control is disabled by default. A developer-only propeller-off bench build is required.")
                .font(.caption).foregroundStyle(.secondary)
            if let advisory = model.latestAdvisory {
                Label(advisory.message, systemImage: "exclamationmark.triangle")
                    .font(.caption)
            }
        }
    }

    var recordingCard: some View {
        card("Session recorder", icon: "externaldrive.badge.timemachine") {
            Text("Session data stays local. Sharing requires preparing a separate privacy-reduced log without GPS coordinates, notes, or absolute timestamps.")
                .font(.caption).foregroundStyle(.secondary)
            Stepper("Finished recordings to keep: \(model.retentionKeep)", value: $model.retentionKeep, in: 0...128)
                .onChange(of: model.retentionKeep) { _, _ in model.retentionPlan = nil }
            Button("Choose a separate backup folder") { model.selectingRetentionBackup = true }
                .disabled(model.recording || model.savingRecording || model.applyingRetention)
                .fileImporter(isPresented: $model.selectingRetentionBackup, allowedContentTypes: [.folder]) { selection in
                    model.retentionPlan = nil
                    switch selection {
                    case .success(let folder): model.retentionBackupFolder = folder
                    case .failure(let error): model.show("Backup folder selection failed: \(error.localizedDescription)")
                    }
                }
            if model.retentionBackupFolder != nil {
                Button("Use private local backup instead") {
                    model.retentionBackupFolder = nil
                    model.retentionPlan = nil
                }
            }
            Button("Preview recording retention") { model.previewRecordingRetention() }
                .disabled(model.recording || model.savingRecording || model.applyingRetention)
            Button("Restore newest verified recording backup") { model.restoreNewestRecordingBackup() }
                .disabled(model.recording || model.savingRecording || model.applyingRetention)
            if let plan = model.retentionPlan, !plan.names.isEmpty {
                if let folder = model.retentionBackupFolder {
                    Text("Copy \(plan.names.count) full recordings (\(plan.bytes) bytes) to \(folder.lastPathComponent) before removing originals. These files may contain precise locations; use a trusted destination.")
                        .font(.caption)
                } else {
                    Text("Archive \(plan.names.count) recordings (\(plan.bytes) bytes) on this device. This does not free device storage.")
                        .font(.caption)
                }
                    .font(.caption)
                ForEach(plan.names, id: \.self) { Text($0).font(.caption) }
                Button("Confirm archive and remove originals", role: .destructive) {
                    model.confirmRecordingRetention()
                }.disabled(model.recording || model.savingRecording || model.applyingRetention)
                Button("Cancel") { model.retentionPlan = nil }
            }
            HStack {
                Button(model.savingRecording ? "Saving…" : (model.recording ? "Stop recording" : "Start recording")) {
                    if model.recording { model.stopRecording() }
                    else { model.startRecording() }
                }
                .buttonStyle(.borderedProminent)
                .disabled(model.savingRecording || model.applyingRetention)
                if model.latestSession != nil && !model.recording && !model.savingRecording {
                    Button("Prepare safe export") { model.prepareSafeExport() }
                }
                if let url = model.shareableSession {
                    ShareLink(item: url) { Label("Share reduced log", systemImage: "square.and.arrow.up") }
                }
            }
        }
    }

}
