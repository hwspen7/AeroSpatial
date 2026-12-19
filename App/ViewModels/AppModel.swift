import Foundation
import CoreMedia
import CoreVideo
import Combine
import AeroSpatialCore

@MainActor
final class AppModel: ObservableObject {
    @Published var mode: DroneMode = .simulation
    @Published var aircraft = AircraftSnapshot(
        uptime: ProcessInfo.processInfo.systemUptime,
        source: .simulator, connected: false, flying: false)
    @Published var head: HeadSample?
    @Published var headSource = "None"
    @Published var headMotionActive = false
    @Published var calibrated = false
    @Published var armed = false
    @Published var recording = false
    @Published var savingRecording = false
    @Published var latestSession: URL?
    @Published var retentionPlan: SessionRetention.Plan?
    @Published var retentionKeep = 16
    @Published var applyingRetention = false
    @Published var selectingRetentionBackup = false
    @Published var retentionBackupFolder: URL?
    var retentionDirectoryOverride: URL?
    var retentionTask: Task<Void, Never>?
    @Published var shareableSession: URL?
    @Published var deviceDiagnosticsURL: URL?
    @Published var studioDiagnosticsEnabled = false
    var studioDiagnosticsTask: Task<Void, Never>?
    @Published var location: GeoPoint?
    @Published var phoneHeading: Double?
    @Published var relativePosition: RelativePosition?
    @Published var headRelativeCue: HeadRelativeCue?
    @Published var latestAdvisory: FlightAdvisory?
    @Published var headStreamQuality: StreamStatistics?
    @Published var aircraftStreamQuality: StreamStatistics?
    @Published var spatialCalibrated = false
    @Published var capabilities = DeviceCapabilities.simulator
    var liveBenchEnabled: Bool { BenchSafety.allowsExperimentalGimbal }
    @Published var message = "Ready for simulation."
    @Published var lastDecision = TrackingStatus.disarmed
    @Published var synchronized = false
    @Published var audioEnabled = false {
        didSet { audio.enabled = audioEnabled; if !audioEnabled { audio.silence() } }
    }
    @Published var invertedPitch = false {
        didSet { tracking.settings.invertPitch = invertedPitch }
    }
    @Published var gain = 0.85 {
        didSet { tracking.settings.pitchGain = gain }
    }
    @Published var demoHeadPitch = 0.0 {
        didSet { updateDemoHead() }
    }
    @Published var demoHeadYaw = 0.0 {
        didSet { updateDemoHead() }
    }

    let motion = HeadMotionService()
    let pilot = PilotLocationService()
    let audio = AudioCueService()
    let beacon = SpatialBeacon()
    var profile = SessionProfile()
    var pairedSkew: Double?
    @Published var listenerHeight: ListenerHeight?
    @Published var measuredHeight = "" {
        didSet { listenerHeight = nil }
    }
    let perception = LivePerception()
    let luma: LumaCapture
    let phoneClock: PhoneClockCapture
    @Published var phoneClockCaptureActive = false
    @Published var phoneClockCaptureURL: URL?
    var phoneClockCaptureRequest: Task<Void, Never>?
    @Published private(set) var clipURL: URL?
    @Published var captureLuma = false {
        didSet {
            guard captureLuma != oldValue else { return }
            if captureLuma {
                clipURL = nil
                do { clipURL = try luma.start() }
                catch { captureLuma = false; show("Cannot open protected video clip.") }
            } else {
                let losses = luma.stop()
                if losses > 0 { show("Clip incomplete. Dropped or interrupted frames: \(losses)") }
            }
        }
    }
    @Published var classifyVideo = false {
        didSet { perception.configure(enabled: classifyVideo && mode == .dji && aircraft.connected) }
    }
    let recorder: SessionRecorder
    let spatialBus: SpatialBus?
    lazy var ingressPublisher = spatialBus.map { SpatialIngressPublisher(bus: $0) }
    var videoPacketPublisher: VideoPacketPublisher?
    let videoDecoder = H264VideoDecodePipeline()
    let decodedFrameEvidence = DecodedFrameEvidence()
    let decodeLatency = NativeRuntimeMetrics(deadlineNanoseconds: 100_000_000)
    var tracking = HeadTrackingController()
    let runtimeSupervisor = SafetySupervisor()
    let controlLatency = NativeRuntimeMetrics(deadlineNanoseconds: 5_000_000)
    var commandGate = GimbalCommandGate()
    var sensorHealth = SensorHealthMonitor()
    var synchronizer = SensorSynchronizer()
    var spatialAwareness = HeadRelativeAwareness()
    var advisor = PassiveAdvisor()
    var adapter: DroneAdapter = SimulatorDroneAdapter()
    var controlCadence: ControlCadence?
    var demoInputEnabled = false
    var started = false

    init(recordingPolicy: SessionHostPolicy? = nil) {
        recorder = SessionRecorder(policy: recordingPolicy ?? .local(allowConfirmedBackups: true))
        let payloadBudget = NativeResourceBudget(limitBytes: 128 * 1024 * 1024)
        luma = LumaCapture(budget: payloadBudget)
        phoneClock = PhoneClockCapture(budget: payloadBudget)
        spatialBus = payloadBudget.flatMap { try? SpatialBus(sharedBudget: $0) }
        // The model does not claim frames are georeferenced or carry camera PTS.
        // Its first live decoded-frame consumer is a bounded metadata monitor.
        videoDecoder.onDecodedFrame = { [decodedFrameEvidence, perception, spatialBus, decodeLatency, luma] pixels, timestamp in
            let time = timestamp.convertScale(1_000_000_000, method: .default)
            let stamp: UInt64 = time.isValid && time.value > 0 ? UInt64(time.value) : 0
            let decoded = DispatchTime.now().uptimeNanoseconds
            if decodedFrameEvidence.record(width: CVPixelBufferGetWidth(pixels),
                height: CVPixelBufferGetHeight(pixels), receivedAtNanoseconds: stamp,
                decodedAtNanoseconds: decoded) {
                _ = decodeLatency?.record(decoded - stamp)
                luma.submit(pixels, stamp: stamp)
                perception.submit(pixels, receipt: stamp, bus: spatialBus)
            }
        }
        motion.onSample = { [weak self] sample in
            guard let self = self else { return }
            self.demoInputEnabled = false
            guard self.sensorHealth.observeHead(sample, receivedAt: ProcessInfo.processInfo.systemUptime) == .accepted,
                  self.synchronizer.append(sample) else { return }
            self.head = sample
            _ = self.ingressPublisher?.send(head: sample)
            self.headSource = "AirPods motion"
            self.log("head", source: "airpods",
                     fields: ["yaw": sample.pose.yaw, "pitch": sample.pose.pitch, "roll": sample.pose.roll,
                              "sensor_uptime": sample.uptime])
        }
        motion.onActiveChange = { [weak self] active in
            guard let self else { return }
            self.headMotionActive = active
            if !active {
                self.disarm()
                self.head = nil
                self.headSource = "None"
                self.tracking.reset()
                self.calibrated = false
                self.measuredHeight = ""
                self.spatialAwareness.reset()
                self.spatialCalibrated = false
                self.headRelativeCue = nil
                self.synchronized = false
                self.beacon.stop()
            }
        }
        motion.onStatus = { [weak self] status in self?.show(status) }
        pilot.onUpdate = { [weak self] position, heading in
            guard let self = self else { return }
            self.location = position
            self.phoneHeading = heading
            (self.adapter as? SimulatorDroneAdapter)?.updatePilotPosition(position)
            self.calculateRelativePosition()
            self.calculateHeadRelativeCue()
        }
        pilot.onStatus = { [weak self] status in self?.show(status) }
        recorder.onWriteFailure = { [weak self] error in
            guard let self, self.recording else { return }
            self.finishRecording(failure: error)
            self.show("Recording interrupted: \(error.localizedDescription)")
        }
        configureAdapter()
    }

    func start() {
        guard !started else { return }
        profile = SessionProfile()
        started = true
        adapter.connect()
        let cadence = ControlCadence()
        controlCadence = cadence
        cadence.start { [weak self, weak cadence] scheduled in
            Task { @MainActor [weak self, weak cadence] in
                guard let self, self.started, self.controlCadence === cadence else { cadence?.completed(scheduledAt: scheduled); return }
                self.controlTick()
                cadence?.completed(scheduledAt: scheduled)
            }
        }
    }

    func stop() {
        if studioDiagnosticsEnabled { toggleStudioDiagnostics() }
        disarm()
        stopHeadMotion()
        demoInputEnabled = false
        synchronizer.reset()
        synchronized = false
        relativePosition = nil
        measuredHeight = ""
        spatialAwareness.reset()
        spatialCalibrated = false
        headRelativeCue = nil
        pilot.stop()
        audio.silence()
        beacon.stop()
        finishPhoneClockCapture()
        captureLuma = false
        classifyVideo = false
        controlCadence?.stop()
        controlCadence = nil
        adapter.disconnect()
        commandGate.reset()
        sensorHealth.reset()
        headStreamQuality = nil
        aircraftStreamQuality = nil
        if recording { stopRecording() }
        started = false
    }

    func switchMode(_ newMode: DroneMode) {
        guard mode != newMode else { return }
        disarm()
        motion.stop()
        adapter.disconnect()
        relativePosition = nil
        finishPhoneClockCapture()
        captureLuma = false
        classifyVideo = false
        tracking.reset()
        calibrated = false
        head = nil
        headSource = "None"
        demoInputEnabled = false
        synchronizer.reset()
        commandGate.reset()
        sensorHealth.reset()
        headStreamQuality = nil
        aircraftStreamQuality = nil
        synchronized = false
        measuredHeight = ""
        spatialAwareness.reset()
        spatialCalibrated = false
        headRelativeCue = nil
        advisor.reset()
        latestAdvisory = nil
        profile = SessionProfile()
        mode = newMode
        configureAdapter()
        if started { adapter.connect() }
        log("mode", source: "app", note: newMode.rawValue)
    }

    func configureAdapter() {
        videoPacketPublisher?.close()
        videoDecoder.markDiscontinuity(resetCounters: true)
        decodedFrameEvidence.reset()
        videoPacketPublisher = mode == .dji ? spatialBus.map { bus in
            VideoPacketPublisher(bus: bus,
                onAccessUnit: { [videoDecoder] unit, timestamp, _ in
                    videoDecoder.accept(unit, receivedAtNanoseconds: timestamp)
                },
                onDiscontinuity: { [videoDecoder, luma] in videoDecoder.markDiscontinuity(); luma.interrupt() })
        } : nil
        adapter = DroneAdapterFactory.make(mode)
        adapter.attachVideoPublisher(videoPacketPublisher)
        adapter.observeCapabilities { [weak self] evidence in
            guard let self else { return }
            // Raw SDK component presence never grants pitch control authorization.
            self.capabilities = evidence?.capabilities(source: .dji) ?? .unverifiedDJI
        }
        capabilities = mode == .simulation ? .simulator : .unverifiedDJI
        aircraft = adapter.snapshot
        adapter.onSnapshot = { [weak self] snapshot in
            guard let self = self else { return }
            // Link-down events must not be dropped just because the previous
            // telemetry timestamp has not advanced. They are not fresh data.
            if !snapshot.connected {
                self.aircraft = snapshot
                self.aircraft.expireMeasurements(at: ProcessInfo.processInfo.systemUptime)
                self.disarm()
                self.tracking.reset()
                self.calibrated = false
                self.synchronizer.reset()
                self.sensorHealth.reset()
                self.synchronized = false
                self.pairedSkew = nil
                self.profile = SessionProfile()
                self.decodedFrameEvidence.reset()
                self.relativePosition = nil
                self.headRelativeCue = nil
                self.measuredHeight = ""
                self.spatialAwareness.reset()
                self.spatialCalibrated = false
                self.audio.silence()
                self.beacon.stop()
                self.captureLuma = false
                self.classifyVideo = false
                for alert in self.advisor.observe(snapshot) {
                    self.latestAdvisory = alert
                    self.log("advisory", source: "advisor", note: alert.code)
                }
                return
            }
            var snapshot = snapshot
            snapshot.expireMeasurements(at: ProcessInfo.processInfo.systemUptime)
            guard self.sensorHealth.observeAircraft(snapshot, receivedAt: ProcessInfo.processInfo.systemUptime) == .accepted,
                  self.synchronizer.append(snapshot) else { return }
            self.aircraft = snapshot
            _ = self.ingressPublisher?.send(telemetry: snapshot)
            self.calculateRelativePosition()
            self.calculateHeadRelativeCue()
            for alert in self.advisor.observe(snapshot) {
                self.latestAdvisory = alert
                self.log("advisory", source: "advisor",
                         fields: ["related_sensor_uptime": alert.uptime], note: alert.code)
                if snapshot.source == .dji {
                    self.audio.announce(alert.message, key: alert.code, interval: 30)
                }
            }
            var fields: [String: Double] = ["sensor_uptime": snapshot.uptime]
            if let time = snapshot.gimbalUptime { fields["gimbal_uptime"] = time }
            if let time = snapshot.batteryUptime { fields["battery_uptime"] = time }
            if let pitch = snapshot.gimbalPitchDegrees { fields["gimbal_pitch"] = pitch }
            if let battery = snapshot.batteryPercent { fields["battery_percent"] = Double(battery) }
            if let position = snapshot.position {
                fields["latitude"] = position.latitude
                fields["longitude"] = position.longitude
            }
            self.log("telemetry", source: snapshot.source.rawValue, fields: fields)
        }
        adapter.onStatus = { [weak self] status in self?.show(status) }
        if let simulator = adapter as? SimulatorDroneAdapter {
            simulator.updatePilotPosition(location)
        }
    }

}
