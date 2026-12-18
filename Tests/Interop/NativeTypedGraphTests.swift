import Foundation
import XCTest
@testable import AeroSpatialCore

final class NativeTypedGraphTests: XCTestCase {
    let manifest = """
    AeroSpatialGraph 1
    source 1 2 6 3 6 17 1
    node first input 1 0 0
    node second relay 1 0 1 first

    """
    let port = NativeTypedGraph.Port(kind: 6, components: 3, unit: 6, frameID: 17, version: 1)
    var bindings: [NativeTypedGraph.Binding] {
        [.init("input", version: 1, operation: 1, port: port),
         .init("relay", version: 1, operation: 2, port: port)]
    }
    func testTypedManifestRunsAndRejectsOldEpochAndWrongFrame() throws {
        let graph = try NativeTypedGraph(manifest: manifest, bindings: bindings, deadlineNS: 1_000_000_000)
        XCTAssertNil(try graph.read("second"))
        let t = NativeTypedGraph.Stamp(stream: 1, domain: 2, sequence: 1, source: 100, mapped: 100, arrival: 101,
                                       uncertainty: 1)
        try graph.push(t, port: port, values: [1, 2, 3])
        let row = try XCTUnwrap(graph.read("second"))
        XCTAssertEqual(row.stamp, t)
        XCTAssertEqual(row.stateNS, 100)
        XCTAssertEqual(row.values, [1, 2, 3])
        XCTAssertThrowsError(try graph.push(t, port: port, values: [1, 2, 3]))
        XCTAssertNil(try graph.read("second"))
        XCTAssertEqual(try graph.read("second", historical: true)?.port, port)
        XCTAssertThrowsError(try NativeTypedGraph(manifest: manifest.replacingOccurrences(of: "relay 1", with: "relay 2"),
                                                 bindings: bindings))
    }
}
