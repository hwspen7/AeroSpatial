import Foundation

/// A source's documented capture clock, kept distinct from local arrival.
/// The two epochs are not compared until independent calibration is supplied.
public struct PassiveCaptureClock {
    public enum Fault: Error, Equatable {
        case invalidTimestamp, outOfOrder, interrupted
    }

    public struct Stamp: Sendable {
        public let receiptNanoseconds: UInt64
        public let sourceNanoseconds: UInt64
        public let sequence: UInt64

        public func header(width: UInt64, height: UInt64) -> Data {
            var data = Data("ASLCLOCK".utf8)
            for number in [receiptNanoseconds,sourceNanoseconds,sequence,width,height] {
                var value = number.littleEndian
                withUnsafeBytes(of: &value) { data.append(contentsOf: $0) }
            }
            return data
        }
    }

    private var previousSource: UInt64 = 0
    private var previousReceipt: UInt64 = 0
    private var sequence: UInt64 = 0
    private var active = true

    public init() {}

    public mutating func consume(captureSeconds: Double, receiptNanoseconds: UInt64) throws -> Stamp {
        guard active else { throw Fault.interrupted }
        let nanos = (captureSeconds * 1_000_000_000).rounded()
        guard nanos.isFinite, nanos >= 1, nanos < Double(Int64.max),
              receiptNanoseconds > 0, receiptNanoseconds <= UInt64(Int64.max) else { throw Fault.invalidTimestamp }
        let capture = UInt64(nanos)
        guard capture > previousSource, receiptNanoseconds > previousReceipt else { throw Fault.outOfOrder }
        guard sequence < UInt64(Int64.max) else { throw Fault.interrupted }
        previousSource = capture
        previousReceipt = receiptNanoseconds
        sequence += 1
        return Stamp(receiptNanoseconds: receiptNanoseconds, sourceNanoseconds: capture, sequence: sequence)
    }

    public mutating func interrupt() { active = false }
}
