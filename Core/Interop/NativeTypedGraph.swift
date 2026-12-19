import AeroSpatialNative

private final class GraphHostClosure {
    let process: @Sendable ([[Double]]) throws -> [Double]
    init(_ process: @escaping @Sendable ([[Double]]) throws -> [Double]) { self.process = process }
}

private let retainGraphHost: ASGraphHostLifetimeV1 = { raw in
    if let raw { _ = Unmanaged<GraphHostClosure>.fromOpaque(raw).retain() }
}

private let releaseGraphHost: ASGraphHostLifetimeV1 = { raw in
    if let raw { Unmanaged<GraphHostClosure>.fromOpaque(raw).release() }
}

private let runGraphHost: ASGraphHostProcessV1 = { raw, inputs, lengths, count, output, capacity in
    guard let raw, let inputs, let lengths, let output,
          (1...63).contains(count), (1...16).contains(capacity) else { return 0 }
    var values = [[Double]]()
    values.reserveCapacity(count)
    for index in 0..<count {
        guard let input = inputs[index], (1...16).contains(lengths[index]) else { return 0 }
        values.append(Array(UnsafeBufferPointer(start: input, count: lengths[index])))
    }
    do {
        let result = try Unmanaged<GraphHostClosure>.fromOpaque(raw).takeUnretainedValue().process(values)
        guard result.count == capacity, result.allSatisfy({ $0.isFinite }) else { return 0 }
        for index in 0..<capacity { output[index] = result[index] }
        return 1
    } catch { return 0 }
}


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
    public struct HostModule {
        public enum InputMode: Equatable { case source, parents }
        public let key: String
        public let version: UInt32
        public let mode: InputMode
        public let inputs: [Port]
        public let output: Port
        public let process: @Sendable ([[Double]]) throws -> [Double]

        public init(_ key: String, version: UInt32, mode: InputMode, inputs: [Port], output: Port,
                    process: @escaping @Sendable ([[Double]]) throws -> [Double]) {
            self.key = key; self.version = version; self.mode = mode; self.inputs = inputs
            self.output = output; self.process = process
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
    public struct IMUEndpoint {
        public let stamp: Stamp
        public let port: Port
        public let referenceClockID: UInt32
        public let values: [Double]
        public init(stamp: Stamp, port: Port, referenceClockID: UInt32, values: [Double]) {
            self.stamp = stamp; self.port = port; self.referenceClockID = referenceClockID
            self.values = values
        }
        fileprivate func native() throws -> ASIMUBracketEndpointV1 {
            guard values.count == 6 else { throw Failure(status: 1) }
            return ASIMUBracketEndpointV1(stamp: stamp.native, port: port.native,
                                           reference_clock_id: referenceClockID,
                                           values: (values[0], values[1], values[2], values[3], values[4], values[5]))
        }
    }

    /// Derives six channels without creating or rewriting a source observation.
    public static func interpolateIMU(_ lower: IMUEndpoint, _ upper: IMUEndpoint, mappedNS: UInt64,
                                      uncertaintyNS: UInt64, watermarkNS: UInt64, windowNS: UInt64,
                                      referenceClockID: UInt32) throws -> [Double] {
        var a = try lower.native(), b = try upper.native()
        var target = ASIMUBracketTargetV1(mapped_ns: mappedNS, uncertainty_ns: uncertaintyNS,
                                           watermark_ns: watermarkNS, window_ns: windowNS,
                                           reference_clock_id: referenceClockID)
        var values = [Double](repeating: 0, count: 6)
        let status = values.withUnsafeMutableBufferPointer {
            as_imu_bracket_v1(&a, &b, &target, $0.baseAddress, $0.count)
        }
        guard status == 0 else { throw Failure(status: status) }
        return values
    }

    public struct Output {
        public let stamp: Stamp
        public let port: Port
        public let values: [Double]
        public let stateNS: UInt64
    }
    public struct Failure: Error { public let status: Int32 }
    private let handle: OpaquePointer

    public convenience init(manifest: String, bindings: [Binding], deadlineNS: UInt64 = 0) throws {
        try self.init(manifest: manifest, bindings: bindings, registeredClocks: [], deadlineNS: deadlineNS)
    }

    public init(manifest: String, bindings: [Binding], registeredClocks: [UInt32],
                deadlineNS: UInt64 = 0) throws {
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
            native.withUnsafeBufferPointer { registry in
                registeredClocks.withUnsafeBufferPointer { clocks in
                    as_graph_open_with_clock_domains_v1(
                        chars, manifest.utf8.count, registry.baseAddress, registry.count, deadlineNS,
                        clocks.baseAddress, clocks.count, &result)
                }
            }
        }
        guard status == 0, let result else { throw Failure(status: status) }
        handle = result
    }

    /// The native module retains each closure until retired workers finish.
    /// Closures must be pure, synchronous and must not reenter or retain their graph.
    public convenience init(manifest: String, hostModules: [HostModule], deadlineNS: UInt64 = 0) throws {
        try self.init(manifest: manifest, hostModules: hostModules, registeredClocks: [], deadlineNS: deadlineNS)
    }

    public init(manifest: String, hostModules: [HostModule], registeredClocks: [UInt32],
                deadlineNS: UInt64 = 0) throws {
        guard (1...262144).contains(manifest.utf8.count), (1...256).contains(hostModules.count),
              hostModules.allSatisfy({
                  (1...96).contains($0.key.utf8.count) && (1...63).contains($0.inputs.count)
                      && ($0.mode != .source || $0.inputs.count == 1)
              }) else { throw Failure(status: 1) }

        let owners = hostModules.map { Unmanaged.passRetained(GraphHostClosure($0.process)) }
        defer { for owner in owners { owner.release() } }
        let keySizes = hostModules.map { $0.key.utf8.count }
        let keys = hostModules.map { item -> UnsafeMutablePointer<CChar> in
            let bytes = item.key.utf8CString
            let pointer = UnsafeMutablePointer<CChar>.allocate(capacity: bytes.count)
            for (index, byte) in bytes.enumerated() { (pointer + index).initialize(to: byte) }
            return pointer
        }
        defer { for (index, key) in keys.enumerated() { key.deinitialize(count: keySizes[index] + 1); key.deallocate() } }
        let ports = hostModules.map { item -> UnsafeMutablePointer<ASGraphPortV1> in
            let pointer = UnsafeMutablePointer<ASGraphPortV1>.allocate(capacity: item.inputs.count)
            for (index, port) in item.inputs.enumerated() { (pointer + index).initialize(to: port.native) }
            return pointer
        }
        defer {
            for (index, pointer) in ports.enumerated() {
                pointer.deinitialize(count: hostModules[index].inputs.count)
                pointer.deallocate()
            }
        }
        let entries = hostModules.enumerated().map { index, item in
            ASGraphHostModuleV1(key: UnsafePointer(keys[index]), key_size: keySizes[index],
                                version: item.version, input_mode: item.mode == .source ? 0 : 1,
                                inputs: UnsafePointer(ports[index]), input_count: item.inputs.count,
                                output: item.output.native, context: owners[index].toOpaque(),
                                retain: retainGraphHost, release: releaseGraphHost, process: runGraphHost)
        }
        var result: OpaquePointer?
        let status = manifest.withCString { chars in
            entries.withUnsafeBufferPointer { registry in
                registeredClocks.withUnsafeBufferPointer { clocks in
                    as_graph_open_host_with_clock_domains_v1(
                        chars, manifest.utf8.count, registry.baseAddress, registry.count, deadlineNS,
                        clocks.baseAddress, clocks.count, &result)
                }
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

    public struct RuntimeProfile: Equatable {
        public let samples, breaches, maximumNS, p95UpperNS, p99UpperNS: UInt64
    }

    /// The C++ worker effort profile includes attempts, not accepted outputs.
    public func profile(_ node: String) throws -> RuntimeProfile {
        var snapshot = ASRuntimeReport()
        let status = node.withCString { name in
            as_graph_profile_v1(handle, name, node.utf8.count, &snapshot)
        }
        guard status == 0 else { throw Failure(status: status) }
        return RuntimeProfile(samples: snapshot.samples, breaches: snapshot.breaches,
                              maximumNS: snapshot.maximum_ns, p95UpperNS: snapshot.p95_upper_ns,
                              p99UpperNS: snapshot.p99_upper_ns)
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
