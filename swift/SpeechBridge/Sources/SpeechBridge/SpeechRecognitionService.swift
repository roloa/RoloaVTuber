@preconcurrency import AVFoundation
import Foundation
import Speech

enum SpeechBridgeError: LocalizedError {
    case alreadyListening
    case analyzerFormatUnavailable
    case localeNotSupported(String)
    case microphonePermissionDenied
    case speechRecognitionPermissionDenied

    var errorDescription: String? {
        switch self {
        case .alreadyListening:
            "Speech recognition is already running."
        case .analyzerFormatUnavailable:
            "SpeechAnalyzer did not provide a compatible audio format."
        case let .localeNotSupported(identifier):
            "The locale \(identifier) is not supported by SpeechTranscriber."
        case .microphonePermissionDenied:
            "Microphone permission was denied."
        case .speechRecognitionPermissionDenied:
            "Speech recognition permission was denied."
        }
    }
}

final class SpeechRecognitionService {
    private let emitter: JSONEmitter
    private let audioEngine = AVAudioEngine()

    private var analyzer: SpeechAnalyzer?
    private var speechTranscriber: SpeechTranscriber?
    private var dictationTranscriber: DictationTranscriber?
    private var analyzerFormat: AVAudioFormat?
    private var converter: AVAudioConverter?
    private var inputContinuation: AsyncStream<AnalyzerInput>.Continuation?
    private var resultsTask: Task<Void, Never>?
    private var isListening = false

    init(emitter: JSONEmitter) {
        self.emitter = emitter
    }

    func start(localeIdentifier: String) async throws {
        guard !isListening else {
            throw SpeechBridgeError.alreadyListening
        }

        try await requestPermissions()

        let requestedLocale = Locale(identifier: localeIdentifier)
        let modules: [any SpeechModule]

        if let locale = await SpeechTranscriber.supportedLocale(
            equivalentTo: requestedLocale
        ) {
            let transcriber = SpeechTranscriber(
                locale: locale,
                preset: .progressiveTranscription
            )
            speechTranscriber = transcriber
            resultsTask = speechResultsTask(for: transcriber)
            modules = [transcriber]
            emitter.emit(.status("engine=speech_transcriber"))
        } else if let locale = await DictationTranscriber.supportedLocale(
            equivalentTo: requestedLocale
        ) {
            let transcriber = DictationTranscriber(
                locale: locale,
                preset: .progressiveLongDictation
            )
            dictationTranscriber = transcriber
            resultsTask = dictationResultsTask(for: transcriber)
            modules = [transcriber]
            emitter.emit(.status("engine=dictation_transcriber"))
        } else {
            throw SpeechBridgeError.localeNotSupported(localeIdentifier)
        }

        try await ensureModel(for: modules)

        let analyzer = SpeechAnalyzer(modules: modules)
        guard let analyzerFormat = await SpeechAnalyzer.bestAvailableAudioFormat(
            compatibleWith: modules
        ) else {
            throw SpeechBridgeError.analyzerFormatUnavailable
        }

        let inputFormat = audioEngine.inputNode.outputFormat(forBus: 0)
        guard let converter = AVAudioConverter(
            from: inputFormat,
            to: analyzerFormat
        ) else {
            throw SpeechBridgeError.analyzerFormatUnavailable
        }

        let (inputSequence, inputContinuation) =
            AsyncStream<AnalyzerInput>.makeStream()

        self.analyzer = analyzer
        self.analyzerFormat = analyzerFormat
        self.converter = converter
        self.inputContinuation = inputContinuation

        try await analyzer.start(inputSequence: inputSequence)
        installAudioTap(inputFormat: inputFormat)

        audioEngine.prepare()
        try audioEngine.start()
        isListening = true
        emitter.emit(.status("listening"))
    }

    func stop() async {
        guard isListening else {
            return
        }

        isListening = false
        audioEngine.stop()
        audioEngine.inputNode.removeTap(onBus: 0)
        inputContinuation?.finish()

        do {
            try await analyzer?.finalizeAndFinishThroughEndOfInput()
        } catch {
            emitter.emit(.error("Failed to finalize transcription: \(error)"))
        }

        if let resultsTask {
            await resultsTask.value
        }

        resultsTask = nil
        inputContinuation = nil
        converter = nil
        analyzerFormat = nil
        analyzer = nil
        speechTranscriber = nil
        dictationTranscriber = nil
        emitter.emit(.status("stopped"))
    }

    static func modelStatus(localeIdentifier: String) async -> BridgeEvent {
        let requestedLocale = Locale(identifier: localeIdentifier)
        let identifier = requestedLocale.identifier(.bcp47)
        let engine: String
        let installed: Bool

        if let locale = await SpeechTranscriber.supportedLocale(
            equivalentTo: requestedLocale
        ) {
            engine = "speech_transcriber"
            installed = await SpeechTranscriber.installedLocales
                .map { $0.identifier(.bcp47) }
                .contains(locale.identifier(.bcp47))
        } else if let locale = await DictationTranscriber.supportedLocale(
            equivalentTo: requestedLocale
        ) {
            engine = "dictation_transcriber"
            installed = await DictationTranscriber.installedLocales
                .map { $0.identifier(.bcp47) }
                .contains(locale.identifier(.bcp47))
        } else {
            engine = "unsupported"
            installed = false
        }

        return BridgeEvent(
            type: "model_status",
            text: nil,
            isFinal: nil,
            value: identifier,
            message: "engine=\(engine),installed=\(installed)"
        )
    }

    static func localeInventory() async -> BridgeEvent {
        let speechLocales = await SpeechTranscriber.supportedLocales
            .map { $0.identifier(.bcp47) }
            .sorted()
            .joined(separator: ",")
        let dictationLocales = await DictationTranscriber.supportedLocales
            .map { $0.identifier(.bcp47) }
            .sorted()
            .joined(separator: ",")

        return BridgeEvent(
            type: "locale_inventory",
            text: nil,
            isFinal: nil,
            value: nil,
            message: "speech=\(speechLocales);dictation=\(dictationLocales)"
        )
    }

    private func requestPermissions() async throws {
        let microphoneGranted = await AVCaptureDevice.requestAccess(for: .audio)
        guard microphoneGranted else {
            throw SpeechBridgeError.microphonePermissionDenied
        }

        let speechStatus = await withCheckedContinuation { continuation in
            SFSpeechRecognizer.requestAuthorization { status in
                continuation.resume(returning: status)
            }
        }
        guard speechStatus == .authorized else {
            throw SpeechBridgeError.speechRecognitionPermissionDenied
        }
    }

    private func ensureModel(
        for modules: [any SpeechModule]
    ) async throws {
        let status = await AssetInventory.status(forModules: modules)
        guard status != .installed else {
            return
        }

        emitter.emit(.status("downloading_model"))
        if let request = try await AssetInventory.assetInstallationRequest(
            supporting: modules
        ) {
            try await request.downloadAndInstall()
        }
        emitter.emit(.status("model_ready"))
    }

    private func speechResultsTask(
        for transcriber: SpeechTranscriber
    ) -> Task<Void, Never> {
        Task.detached(priority: .userInitiated) { [emitter, transcriber] in
            do {
                for try await result in transcriber.results {
                    Self.emitResult(
                        text: result.text,
                        isFinal: result.isFinal,
                        emitter: emitter
                    )
                }
            } catch is CancellationError {
                // Normal shutdown.
            } catch {
                emitter.emit(.error("Speech result stream failed: \(error)"))
            }
        }
    }

    private func dictationResultsTask(
        for transcriber: DictationTranscriber
    ) -> Task<Void, Never> {
        Task.detached(priority: .userInitiated) { [emitter, transcriber] in
            do {
                for try await result in transcriber.results {
                    Self.emitResult(
                        text: result.text,
                        isFinal: result.isFinal,
                        emitter: emitter
                    )
                }
            } catch is CancellationError {
                // Normal shutdown.
            } catch {
                emitter.emit(.error("Dictation result stream failed: \(error)"))
            }
        }
    }

    private static func emitResult(
        text: AttributedString,
        isFinal: Bool,
        emitter: JSONEmitter
    ) {
        let plainText = String(text.characters)
        guard !plainText.isEmpty else {
            return
        }
        emitter.emit(.transcription(plainText, isFinal: isFinal))
    }

    private func installAudioTap(inputFormat: AVAudioFormat) {
        audioEngine.inputNode.installTap(
            onBus: 0,
            bufferSize: 4096,
            format: inputFormat
        ) { [weak self] buffer, _ in
            guard let self else {
                return
            }

            do {
                let converted = try self.convert(buffer)
                self.inputContinuation?.yield(AnalyzerInput(buffer: converted))
            } catch {
                self.emitter.emit(.error("Audio conversion failed: \(error)"))
            }
        }
    }

    private func convert(
        _ inputBuffer: AVAudioPCMBuffer
    ) throws -> AVAudioPCMBuffer {
        guard let converter, let analyzerFormat else {
            throw SpeechBridgeError.analyzerFormatUnavailable
        }

        let ratio = analyzerFormat.sampleRate / inputBuffer.format.sampleRate
        let capacity = AVAudioFrameCount(
            (Double(inputBuffer.frameLength) * ratio).rounded(.up)
        )
        guard let outputBuffer = AVAudioPCMBuffer(
            pcmFormat: analyzerFormat,
            frameCapacity: capacity
        ) else {
            throw SpeechBridgeError.analyzerFormatUnavailable
        }

        let inputState = ConverterInputState()
        var conversionError: NSError?
        let status = converter.convert(
            to: outputBuffer,
            error: &conversionError
        ) { _, inputStatus in
            if inputState.supplied {
                inputStatus.pointee = .noDataNow
                return nil
            }

            inputState.supplied = true
            inputStatus.pointee = .haveData
            return inputBuffer
        }

        if let conversionError {
            throw conversionError
        }
        guard status == .haveData || status == .inputRanDry else {
            throw SpeechBridgeError.analyzerFormatUnavailable
        }

        return outputBuffer
    }
}

private final class ConverterInputState: @unchecked Sendable {
    var supplied = false
}
