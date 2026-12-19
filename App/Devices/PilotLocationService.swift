import CoreLocation
import AeroSpatialCore

@MainActor
final class PilotLocationService: NSObject, CLLocationManagerDelegate {
    var onUpdate: ((GeoPoint?, Double?) -> Void)?
    var onStatus: ((String) -> Void)?
    private let manager = CLLocationManager()
    private var requested = false
    private var position: GeoPoint?
    private var heading: Double?
    private(set) var horizontalAccuracy: Double?
    private(set) var lastPositionUptime: TimeInterval?
    private(set) var lastHeadingUptime: TimeInterval?
    private(set) var headingAccuracyDegrees: Double?

    override init() {
        super.init()
        manager.delegate = self
        manager.desiredAccuracy = kCLLocationAccuracyBest
        manager.headingFilter = 5
    }

    func start() {
        guard CLLocationManager.locationServicesEnabled() else {
            onStatus?("Location services are disabled.")
            return
        }
        requested = true
        manager.requestWhenInUseAuthorization()
        refreshPermission()
    }

    private func invalidate() {
        horizontalAccuracy = nil
        position = nil
        heading = nil
        lastPositionUptime = nil
        lastHeadingUptime = nil
        headingAccuracyDegrees = nil
        onUpdate?(nil, nil)
    }

    func stop() {
        requested = false
        invalidate()
        manager.stopUpdatingLocation()
        manager.stopUpdatingHeading()
    }

    private func refreshPermission() {
        guard requested else { return }
        switch manager.authorizationStatus {
        case .authorizedAlways, .authorizedWhenInUse:
            manager.startUpdatingLocation()
            if CLLocationManager.headingAvailable() { manager.startUpdatingHeading() }
        case .restricted, .denied:
            invalidate()
            onStatus?("Location permission denied. Relative position cues are unavailable.")
        default:
            break
        }
    }

    nonisolated func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        Task { @MainActor [weak self] in self?.refreshPermission() }
    }

    nonisolated func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard let last = locations.last else { return }
        Task { @MainActor [weak self] in self?.updateLocation(last) }
    }

    private func updateLocation(_ location: CLLocation) {
        guard requested else { return }
        guard location.horizontalAccuracy > 0, location.horizontalAccuracy <= 100 else {
            horizontalAccuracy = nil
            position = nil
            lastPositionUptime = nil
            onUpdate?(nil, heading)
            return
        }
        guard let time = ObservationPolicy.hostTime(measured: location.timestamp, wall: Date(),
                uptime: ProcessInfo.processInfo.systemUptime), time >= (lastPositionUptime ?? 0) else { return }
        horizontalAccuracy = location.horizontalAccuracy
        lastPositionUptime = time
        position = GeoPoint(latitude: location.coordinate.latitude,
                            longitude: location.coordinate.longitude)
        onUpdate?(position, heading)
    }

    nonisolated func locationManager(_ manager: CLLocationManager, didUpdateHeading newHeading: CLHeading) {
        let timestamp = newHeading.timestamp
        let accuracy = newHeading.headingAccuracy
        let north = newHeading.trueHeading
        Task { @MainActor [weak self] in
            self?.updateHeading(timestamp: timestamp, accuracy: accuracy, north: north)
        }
    }

    private func updateHeading(timestamp: Date, accuracy: Double, north: Double) {
        guard requested else { return }
        guard let time = ObservationPolicy.hostTime(measured: timestamp, wall: Date(),
                uptime: ProcessInfo.processInfo.systemUptime), time >= (lastHeadingUptime ?? 0) else { return }
        guard accuracy >= 0, north >= 0 else {
            heading = nil
            headingAccuracyDegrees = nil
            lastHeadingUptime = nil
            onStatus?("True-north heading unavailable. Geographic audio alignment is disabled.")
            onUpdate?(position, nil)
            return
        }
        heading = north
        lastHeadingUptime = time
        headingAccuracyDegrees = accuracy
        onUpdate?(position, heading)
    }

    nonisolated func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        let message = error.localizedDescription
        Task { @MainActor [weak self] in
            guard let self, self.requested else { return }
            self.invalidate()
            self.onStatus?("Location: \(message)")
        }
    }
}
