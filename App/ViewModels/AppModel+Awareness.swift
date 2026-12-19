import Foundation
import AeroSpatialCore

@MainActor
extension AppModel {
    func previewBeacon() {
        calculateHeadRelativeCue()
        guard let cue = headRelativeCue, cue.distanceMeters > 0 else {
            show("Precise location, level head and fresh alignment required.")
            return
        }
        var elevation = 0.0
        if !measuredHeight.isEmpty {
            guard let location, let angle = listenerHeight?.elevation(
                now: ProcessInfo.processInfo.systemUptime, location: location,
                aircraft: aircraft, distance: cue.distanceMeters, accuracy: pilot.horizontalAccuracy ?? .infinity) else {
                listenerHeight = nil
                show("Recalibrate stationary height with fresh altitude, or clear the height field.")
                return
            }
            elevation = angle
        }
        do { try beacon.play(azimuth: cue.relativeBearingDegrees, elevation: elevation) }
        catch { show(error.localizedDescription) }
    }

    func calibrateSpatialAudio() {
        let now = ProcessInfo.processInfo.systemUptime
        guard let head = head, let heading = phoneHeading,
              let headingUptime = pilot.lastHeadingUptime,
              now - headingUptime <= 2, now - head.uptime <= 0.4,
              now >= head.uptime,
              let accuracy = pilot.headingAccuracyDegrees,
              let calibration = CompassCalibration(
                sample: head, heading: heading, headingAccuracy: accuracy) else {
            show("Spatial alignment needs fresh head motion and a compass accuracy of 20° or better.")
            return
        }
        listenerHeight = nil
        if !measuredHeight.isEmpty {
            guard let meters = Double(measuredHeight), let location,
                  aircraft.connected, ObservationPolicy.fresh(aircraft.uptime, at: now),
                  ObservationPolicy.fresh(pilot.lastPositionUptime, at: now),
                  let uncertainty = pilot.horizontalAccuracy,
                  let reference = ListenerHeight(meters: meters, time: now, origin: location, accuracy: uncertainty) else {
                show("Enter a measured height in meters with fresh positions, or clear for horizontal cues.")
                return
            }
            listenerHeight = reference
        }
        spatialAwareness.setCalibration(calibration)
        spatialCalibrated = true
        calculateHeadRelativeCue()
        log("spatial_alignment", source: "app", fields: [
            "head_yaw": head.pose.yaw, "phone_heading": heading, "heading_accuracy": accuracy])
        show("Audio alignment set. Keep head and phone pointed forward together during calibration.")
    }

    func calculateHeadRelativeCue() {
        guard aircraft.connected, let head = head, let pilotFix = location, let target = aircraft.position,
              let pilotUptime = pilot.lastPositionUptime else {
            listenerHeight = nil
            headRelativeCue = nil
            return
        }
        let now = ProcessInfo.processInfo.systemUptime
        if let reference = listenerHeight, !reference.valid(now: now, location: pilotFix,
            aircraft: aircraft, accuracy: pilot.horizontalAccuracy ?? .infinity) { listenerHeight = nil }
        let candidate = spatialAwareness.cue(
            head: head, now: ProcessInfo.processInfo.systemUptime,
            pilot: pilotFix, pilotFixUptime: pilotUptime,
            target: target, targetFixUptime: aircraft.uptime)
        guard let candidate, ListenerHeight.directionReliable(accuracy: pilot.horizontalAccuracy,
                range: candidate.distanceMeters, pose: head.pose) else {
            headRelativeCue = nil
            return
        }
        headRelativeCue = candidate
    }

    func calculateRelativePosition() {
        let now = ProcessInfo.processInfo.systemUptime
        guard ObservationPolicy.fresh(aircraft.uptime, at: now),
              ObservationPolicy.fresh(pilot.lastPositionUptime, at: now),
              ObservationPolicy.fresh(pilot.lastHeadingUptime, at: now),
              let location = location, let target = aircraft.position,
              let heading = phoneHeading, aircraft.connected else {
            relativePosition = nil
            return
        }
        // Relative to the phone compass, not gaze. Absolute AirPods yaw is not geographic heading.
        let candidate = Geodesy.relativePosition(from: location, to: target,
                                                     observerHeadingDegrees: heading)
        guard let candidate, let accuracy = pilot.horizontalAccuracy,
              accuracy <= min(5, candidate.distanceMeters * 0.25),
              (pilot.headingAccuracyDegrees ?? .infinity) <= 20 else {
            relativePosition = nil
            return
        }
        relativePosition = candidate
    }

}
