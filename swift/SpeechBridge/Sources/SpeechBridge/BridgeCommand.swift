import Foundation

struct BridgeCommand: Decodable {
    let command: String
    let locale: String?
}

func standardInputLines() -> AsyncStream<String> {
    AsyncStream { continuation in
        DispatchQueue.global(qos: .userInitiated).async {
            while let line = readLine() {
                continuation.yield(line)
            }
            continuation.finish()
        }
    }
}
