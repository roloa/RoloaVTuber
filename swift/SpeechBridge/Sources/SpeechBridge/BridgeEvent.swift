import Foundation

struct BridgeEvent: Encodable {
    let type: String
    let text: String?
    let isFinal: Bool?
    let value: String?
    let message: String?

    static func status(_ value: String) -> BridgeEvent {
        BridgeEvent(
            type: "status",
            text: nil,
            isFinal: nil,
            value: value,
            message: nil
        )
    }

    static func transcription(_ text: String, isFinal: Bool) -> BridgeEvent {
        BridgeEvent(
            type: isFinal ? "final" : "partial",
            text: text,
            isFinal: isFinal,
            value: nil,
            message: nil
        )
    }

    static func error(_ message: String) -> BridgeEvent {
        BridgeEvent(
            type: "error",
            text: nil,
            isFinal: nil,
            value: nil,
            message: message
        )
    }
}

final class JSONEmitter: @unchecked Sendable {
    private let encoder = JSONEncoder()
    private let lock = NSLock()

    func emit(_ event: BridgeEvent) {
        lock.lock()
        defer { lock.unlock() }

        do {
            var data = try encoder.encode(event)
            data.append(0x0A)
            FileHandle.standardOutput.write(data)
        } catch {
            FileHandle.standardError.write(
                Data("Failed to encode bridge event: \(error)\n".utf8)
            )
        }
    }

    func log(_ message: String) {
        lock.lock()
        defer { lock.unlock() }
        FileHandle.standardError.write(Data("\(message)\n".utf8))
    }
}
