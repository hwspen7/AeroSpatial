import CoreLocation
import AeroSpatialCore

@MainActor
final class PilotLocationService: NSObject, CLLocationManagerDelegate {
    var onUpdate: ((GeoPoint?, Double?) -> Void)?
    var onStatus: ((String) -> Void)?
    private let manager = CLLocationManager()
    private var position: GeoPoint?
    private var heading: Double?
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
        manager.requestWhenInUseAuthorization()
        refreshPermission()
    }

    private func invalidate() {
        position = nil
        heading = nil
        lastPositionUptime = nil
        lastHeadingUptime = nil
        headingAccuracyDegrees = nil
        onUpdate?(nil, nil)
    }

    func stop() {
        invalidate()
        manager.stopUpdatingLocation()
        manager.stopUpdatingHeading()
    }

    private func refreshPermission() {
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

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        refreshPermission()
    }

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard let location = locations.last, location.horizontalAccuracy > 0,
              location.horizontalAccuracy <= 100 else { return }
        guard let time = ObservationPolicy.hostTime(measured: location.timestamp, wall: Date(),
                uptime: ProcessInfo.processInfo.systemUptime), time >= (lastPositionUptime ?? 0) else { return }
        lastPositionUptime = time
        position = GeoPoint(latitude: location.coordinate.latitude,
                            longitude: location.coordinate.longitude)
        onUpdate?(position, heading)
    }

    func locationManager(_ manager: CLLocationManager, didUpdateHeading newHeading: CLHeading) {
        guard let time = ObservationPolicy.hostTime(measured: newHeading.timestamp, wall: Date(),
                uptime: ProcessInfo.processInfo.systemUptime), time >= (lastHeadingUptime ?? 0) else { return }
        guard newHeading.headingAccuracy >= 0, newHeading.trueHeading >= 0 else {
            heading = nil
            headingAccuracyDegrees = nil
            lastHeadingUptime = nil
            onStatus?("True-north heading unavailable. Geographic audio alignment is disabled.")
            onUpdate?(position, nil)
            return
        }
        heading = newHeading.trueHeading
        lastHeadingUptime = time
        headingAccuracyDegrees = newHeading.headingAccuracy
        onUpdate?(position, heading)
    }

    func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        invalidate()
        onStatus?("Location: \(error.localizedDescription)")
    }
}
