import Dispatch
import Foundation
import FoundationNetworking
import Glibc

// The pinned minimal Swift image has FoundationNetworking, not the curl CLI.
guard CommandLine.arguments.count == 3,
      let remote = URL(string: CommandLine.arguments[1]),
      remote.scheme == "https", remote.user == nil, remote.password == nil else {
    fputs("Expected an authenticated-transport URL and a fresh destination\n", stderr)
    exit(2)
}
let target = URL(fileURLWithPath: CommandLine.arguments[2])
let configuration = URLSessionConfiguration.ephemeral
configuration.timeoutIntervalForRequest = 60
configuration.timeoutIntervalForResource = 120
let session = URLSession(configuration: configuration)
session.downloadTask(with: remote) { staged, response, error in
    do {
        if let error { throw error }
        guard let staged, let http = response as? HTTPURLResponse,
              http.url?.scheme == "https", http.statusCode == 200 else {
            throw URLError(.badServerResponse)
        }
        try FileManager.default.moveItem(at: staged, to: target)
        exit(0)
    } catch {
        fputs("Pinned runtime download failed: \(error)\n", stderr)
        exit(1)
    }
}.resume()
dispatchMain()
