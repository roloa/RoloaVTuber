import AppKit
import Foundation

@main
struct SpeechBridgeApp {
    static func main() async {
        let emitter = JSONEmitter()
        let arguments = CommandLine.arguments
        let defaultLocale = localeArgument(from: arguments) ?? "ja-JP"

        if arguments.contains("--list-locales") {
            emitter.emit(await SpeechRecognitionService.localeInventory())
            return
        }

        if arguments.contains("--check") {
            emitter.emit(
                await SpeechRecognitionService.modelStatus(
                    localeIdentifier: defaultLocale
                )
            )
            return
        }

        NSApplication.shared.setActivationPolicy(.accessory)
        let service = SpeechRecognitionService(emitter: emitter)
        emitter.emit(.status("ready"))

        if arguments.contains("--listen") {
            do {
                try await service.start(localeIdentifier: defaultLocale)
            } catch {
                emitter.emit(.error(error.localizedDescription))
                return
            }

            if let duration = durationArgument(from: arguments) {
                try? await Task.sleep(
                    nanoseconds: UInt64(duration * 1_000_000_000)
                )
                await service.stop()
                return
            }
        }

        let decoder = JSONDecoder()
        for await line in standardInputLines() {
            guard let data = line.data(using: .utf8) else {
                emitter.emit(.error("Command is not valid UTF-8."))
                continue
            }

            do {
                let command = try decoder.decode(BridgeCommand.self, from: data)
                switch command.command {
                case "start":
                    try await service.start(
                        localeIdentifier: command.locale ?? defaultLocale
                    )
                case "stop":
                    await service.stop()
                case "quit":
                    await service.stop()
                    return
                case "ping":
                    emitter.emit(.status("ready"))
                default:
                    emitter.emit(
                        .error("Unknown command: \(command.command)")
                    )
                }
            } catch {
                emitter.emit(.error("Invalid command: \(error)"))
            }
        }

        await service.stop()
    }

    private static func localeArgument(from arguments: [String]) -> String? {
        guard let index = arguments.firstIndex(of: "--locale") else {
            return nil
        }

        let valueIndex = arguments.index(after: index)
        guard valueIndex < arguments.endIndex else {
            return nil
        }
        return arguments[valueIndex]
    }

    private static func durationArgument(from arguments: [String]) -> Double? {
        guard let index = arguments.firstIndex(of: "--duration") else {
            return nil
        }

        let valueIndex = arguments.index(after: index)
        guard valueIndex < arguments.endIndex,
              let duration = Double(arguments[valueIndex]),
              duration > 0 else {
            return nil
        }
        return duration
    }
}
