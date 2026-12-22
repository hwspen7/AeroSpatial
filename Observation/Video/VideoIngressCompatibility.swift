import AeroSpatialPortableCore

public extension VideoIngress {
    @discardableResult
    mutating func publish(_ frame: EncodedFrame, to bus: SpatialBus) -> Bool {
        publish(frame, to: bus, stream: .video)
    }
}
