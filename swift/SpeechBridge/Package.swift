// swift-tools-version: 6.2

import Foundation
import PackageDescription

let packageDirectory = URL(fileURLWithPath: #filePath)
    .deletingLastPathComponent()
    .path
let infoPlistPath = "\(packageDirectory)/Resources/Info.plist"

let package = Package(
    name: "SpeechBridge",
    platforms: [
        .macOS(.v26),
    ],
    products: [
        .executable(name: "SpeechBridge", targets: ["SpeechBridge"]),
    ],
    targets: [
        .executableTarget(
            name: "SpeechBridge",
            linkerSettings: [
                .linkedFramework("AppKit"),
                .linkedFramework("AVFoundation"),
                .linkedFramework("Speech"),
                .unsafeFlags([
                    "-Xlinker", "-sectcreate",
                    "-Xlinker", "__TEXT",
                    "-Xlinker", "__info_plist",
                    "-Xlinker", infoPlistPath,
                ]),
            ]
        ),
    ],
    swiftLanguageModes: [.v5]
)
