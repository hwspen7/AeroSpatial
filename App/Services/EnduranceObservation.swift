import AeroSpatialCore
import Combine
import Darwin
import Foundation
import UIKit

/// Independent opt-in diagnostic. No flight commands, media, GPS, networking,
/// activity claims for a terminated process, or operator attestations.
@MainActor
final class EnduranceObservation: ObservableObject {
    @Published private(set) var active = false
    @Published private(set) var summary = "Not recording endurance diagnostics."
    @Published private(set) var observedFreeBytes: UInt64?
    @Published private(set) var traceName: String?

    private var trace: EnduranceResourceTrace?
    private var origin: ContinuousClock.Instant?
    private var sampler: Task<Void, Never>?
    private var applicationActive = true
    private var priorBatteryMonitoring = false
    private var recorderRecords: (@MainActor () -> UInt64)?
    private static let minimumFreeBytes: UInt64 = 64 * 1024 * 1024

    func start(readRecords: @escaping @MainActor () -> UInt64) {
        guard !active, applicationActive else { return }
        traceName = nil
        observedFreeBytes = nil
        do {
            var folder = try FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask,
                appropriateFor: nil, create: true).appendingPathComponent("AeroSpatialEndurance", isDirectory: true)
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true,
                attributes: [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication])
            var attributes = URLResourceValues()
            attributes.isExcludedFromBackup = true
            try folder.setResourceValues(attributes)
            let free = try Self.freeBytes(in: folder)
            observedFreeBytes = free
            guard free >= Self.minimumFreeBytes else {
                summary = "Endurance trace not started: insufficient free storage."
                return
            }
            let file = folder.appendingPathComponent("resources-\(UUID().uuidString).jsonl")
#if targetEnvironment(simulator)
            let source: EnduranceResourceTrace.Source = .simulator
#else
            let source: EnduranceResourceTrace.Source = .iosProcess
#endif
            let current = try EnduranceResourceTrace(at: file, source: source)
            origin = ContinuousClock().now
            try current.append(.start, elapsedNanoseconds: elapsedNanoseconds())
            trace = current
            traceName = file.lastPathComponent
            recorderRecords = readRecords
            priorBatteryMonitoring = UIDevice.current.isBatteryMonitoringEnabled
            UIDevice.current.isBatteryMonitoringEnabled = true
            active = true
            summary = "Endurance resource observations are being saved on this phone."
            sampler = Task { [weak self] in
                do {
                    try await Task.sleep(for: .seconds(1))
                    while !Task.isCancelled {
                        self?.sample(folder: folder)
                        try await Task.sleep(for: .seconds(30))
                    }
                } catch { /* token owner stopped collection */ }
            }
        } catch {
            summary = "Could not open protected endurance trace."
        }
    }

    func scene(active nowActive: Bool) {
        guard applicationActive != nowActive else { return }
        applicationActive = nowActive
        guard active else { return }
        do {
            try trace?.append(nowActive ? .foreground : .background,
                              elapsedNanoseconds: elapsedNanoseconds())
        } catch {
            close(summary: "Endurance trace stopped: lifecycle observation could not be saved.")
        }
    }

    func stop() {
        guard active else { return }
        do {
            try trace?.finish(elapsedNanoseconds: elapsedNanoseconds())
            close(summary: "Endurance trace saved locally. This is resource evidence only.")
        } catch {
            close(summary: "Endurance trace stopped with a write or storage failure.")
        }
    }

    private func close(summary: String) {
        sampler?.cancel()
        sampler = nil
        trace = nil
        recorderRecords = nil
        origin = nil
        UIDevice.current.isBatteryMonitoringEnabled = priorBatteryMonitoring
        active = false
        self.summary = summary
    }

    private func elapsedNanoseconds() throws -> UInt64 {
        guard let origin else { throw EnduranceResourceTrace.Failure.invalidState }
        let elapsed = origin.duration(to: ContinuousClock().now).components
        guard elapsed.seconds >= 0, elapsed.seconds < 86_400, elapsed.attoseconds >= 0 else {
            throw EnduranceResourceTrace.Failure.invalidObservation
        }
        return UInt64(elapsed.seconds) * 1_000_000_000 + UInt64(elapsed.attoseconds / 1_000_000_000) + 1
    }

    private func sample(folder: URL) {
        guard active, applicationActive, let recorderRecords else { return }
        do {
            let free = try Self.freeBytes(in: folder)
            observedFreeBytes = free
            let device = UIDevice.current
            let battery = device.batteryLevel
            let charging: Bool
            switch device.batteryState {
            case .charging, .full: charging = true
            case .unplugged: charging = false
            case .unknown: throw EnduranceResourceTrace.Failure.invalidObservation
            @unknown default: throw EnduranceResourceTrace.Failure.invalidObservation
            }
            let thermal: EnduranceResourceSample.Thermal
            switch ProcessInfo.processInfo.thermalState {
            case .nominal: thermal = .nominal
            case .fair: thermal = .fair
            case .serious: thermal = .serious
            case .critical: thermal = .critical
            @unknown default: throw EnduranceResourceTrace.Failure.invalidObservation
            }
            let row = try EnduranceResourceSample(thermal: thermal, batteryPercent: Double(battery) * 100,
                charging: charging, residentBytes: Self.residentBytes(), freeBytes: free,
                durableRecords: recorderRecords())
            try trace?.append(.sample(row), elapsedNanoseconds: elapsedNanoseconds())
            if free < Self.minimumFreeBytes || thermal == .serious || thermal == .critical || charging {
                close(summary: "Endurance trace stopped: storage, temperature, or external-power condition.")
            }
        } catch {
            close(summary: "Endurance trace stopped: resource observation or durable write unavailable.")
        }
    }

    private static func freeBytes(in directory: URL) throws -> UInt64 {
        guard let size = try FileManager.default.attributesOfFileSystem(forPath: directory.path)[.systemFreeSize]
            as? NSNumber, size.int64Value >= 0 else {
            throw EnduranceResourceTrace.Failure.invalidObservation
        }
        return size.uint64Value
    }

    private static func residentBytes() throws -> UInt64 {
        var info = mach_task_basic_info()
        let capacity = MemoryLayout<mach_task_basic_info>.size / MemoryLayout<integer_t>.size
        var size = mach_msg_type_number_t(capacity)
        let status = withUnsafeMutablePointer(to: &info) { pointer in
            pointer.withMemoryRebound(to: integer_t.self, capacity: capacity) {
                task_info(mach_task_self_, task_flavor_t(MACH_TASK_BASIC_INFO), $0, &size)
            }
        }
        guard status == KERN_SUCCESS, size == mach_msg_type_number_t(capacity) else {
            throw EnduranceResourceTrace.Failure.invalidObservation
        }
        return UInt64(info.resident_size)
    }
}
