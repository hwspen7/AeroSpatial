import AeroSpatialNative

/// The host supplies typed contracts and names for the portable relay registry.
/// This wrapper owns a native handle and never interprets a file as executable code.
public final class NativeTypedGraph {
    public struct Port: Equatable {
        public let kind, components, unit, frameID, version: UInt32
        public init(kind: UInt32, components: UInt32, unit: UInt32, frameID: UInt32, version: UInt32) {
            self.kind = kind; self.components = components; self.unit = unit
            self.frameID = frameID; self.version = version
        }
        fileprivate var native: ASGraphPortV1 {
            ASGraphPortV1(kind: kind, components: components, unit: unit, frame_id: frameID, version: version)
        }
    }
    public struct Binding {
        public let key: String
        public let version, operation: UInt32
        public let port: Port
        public init(_ key: String, version: UInt32, operation: UInt32, port: Port) {
            self.key = key; self.version = version; self.operation = operation; self.port = port
        }
    }
    public struct Stamp: Equatable {
        public let stream, domain: UInt32
        public let sequence, source, mapped, arrival, uncertainty: UInt64
        public init(stream: UInt32, domain: UInt32, sequence: UInt64, source: UInt64,
                    mapped: UInt64, arrival: UInt64, uncertainty: UInt64) {
            self.stream = stream; self.domain = domain; self.sequence = sequence
            self.source = source; self.mapped = mapped; self.arrival = arrival; self.uncertainty = uncertainty
        }
        fileprivate var native: ASGraphStampV1 {
            ASGraphStampV1(stream: stream, domain: domain, sequence: sequence, source_ns: source,
                           mapped_ns: mapped, arrival_ns: arrival, uncertainty_ns: uncertainty)
        }
    }
    public struct Output {
        public let stamp: Stamp
        public let port: Port
        public let values: [Double]
        public let stateNS: UInt64
    }
    public struct Failure: Error { public let status: Int32 }
    private let handle: OpaquePointer

    public init(manifest: String, bindings: [Binding], deadlineNS: UInt64 = 0) throws {
        guard 1...262144 ~= manifest.utf8.count, 1...256 ~= bindings.count,
              bindings.allSatisfy({ 1...96 ~= $0.key.utf8.count }) else { throw Failure(status: 1) }
        // Each key remains alive until the synchronous open call returns.
        let sizes = bindings.map { $0.key.utf8.count }
        let buffers = bindings.map { item -> UnsafeMutablePointer<CChar> in
            let bytes = item.key.utf8CString
            let p = UnsafeMutablePointer<CChar>.allocate(capacity: bytes.count)
            for (i, byte) in bytes.enumerated() { (p+i).initialize(to: byte) }
            return p
        }
        defer { for (i, p) in buffers.enumerated() { p.deinitialize(count: sizes[i]+1); p.deallocate() } }
        let native = bindings.enumerated().map { i, item in
            ASGraphBindingV1(key: UnsafePointer(buffers[i]), key_size: sizes[i], version: item.version,
                             operation: item.operation, port: item.port.native)
        }
        var result: OpaquePointer?
        let status = manifest.withCString { chars in
            native.withUnsafeBufferPointer {
                as_graph_open_v1(chars, manifest.utf8.count, $0.baseAddress, $0.count, deadlineNS, &result)
            }
        }
        guard status == 0, let result else { throw Failure(status: status) }
        handle = result
    }

    deinit { as_graph_close_v1(handle) }

    public func push(_ stamp: Stamp, port: Port, values: [Double]) throws {
        var s = stamp.native, p = port.native
        let status = values.withUnsafeBufferPointer {
            as_graph_push_v1(handle, &s, &p, $0.baseAddress, $0.count)
        }
        if status != 0 { throw Failure(status: status) }
    }

    public func read(_ node: String, historical: Bool = false) throws -> Output? {
        var s = ASGraphStampV1(), p = ASGraphPortV1(), state: UInt64 = 0
        var values = [Double](repeating: 0, count: 16)
        let status = node.withCString { name in
            values.withUnsafeMutableBufferPointer {
                as_graph_read_v1(handle, name, node.utf8.count, historical ? 1 : 0,
                                 &s, &p, $0.baseAddress, $0.count, &state)
            }
        }
        if status == 5 { return nil }
        guard status == 0, p.components <= 16 else { throw Failure(status: status) }
        return Output(stamp: Stamp(stream: s.stream, domain: s.domain, sequence: s.sequence,
                                   source: s.source_ns, mapped: s.mapped_ns, arrival: s.arrival_ns,
                                   uncertainty: s.uncertainty_ns),
                      port: Port(kind: p.kind, components: p.components, unit: p.unit,
                                 frameID: p.frame_id, version: p.version),
                      values: Array(values.prefix(Int(p.components))), stateNS: state)
    }
}
