import SwiftUI

@MainActor
struct EnduranceObservationCard: View {
    @Environment(\.scenePhase) private var scenePhase
    @StateObject private var observer = EnduranceObservation()
    let recorder: SessionRecorder

    var body: some View {
        GroupBox("Local iPhone endurance evidence") {
            VStack(alignment: .leading, spacing: 8) {
                Text(observer.summary)
                if let free = observer.observedFreeBytes {
                    Text("Observed free storage: \(free) bytes")
                }
                if let name = observer.traceName {
                    Text(name).font(.caption.monospaced()).textSelection(.enabled)
                }
                Button(observer.active ? "Stop endurance observations" : "Start endurance observations") {
                    if observer.active { observer.stop() }
                    else { observer.start { recorder.durableRecords } }
                }
                Text("Opt in to a protected on-device trace. Start the separate session recorder for workload evidence.")
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
        .onChange(of: scenePhase) { _, phase in
            switch phase {
            case .active: observer.scene(active: true)
            case .background: observer.scene(active: false)
            case .inactive: break
            @unknown default: break
            }
        }
    }
}
