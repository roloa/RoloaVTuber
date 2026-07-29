# SpeechBridge

macOS 26のSpeechフレームワークを利用し、マイク音声の文字起こし結果を
JSON Linesとして標準出力へ送るヘルパーです。

## ビルド

```bash
./scripts/build_app.sh
```

生成先:

```text
build/SpeechBridge.app
```

## モデル状態の確認

```bash
build/SpeechBridge.app/Contents/MacOS/SpeechBridge \
  --check \
  --locale ja-JP
```

対応ロケールの診断:

```bash
build/SpeechBridge.app/Contents/MacOS/SpeechBridge --list-locales
```

## 文字起こし

マイク権限を正しく関連付けるため、文字起こし時は実行ファイルを直接起動せず、
macOSのLaunchServices経由でアプリを起動します。

Finderから試す場合は、`launch_test.command`をダブルクリックします。30秒間の
文字起こし結果がターミナルへ表示され、終了後はEnterキーを押すまで画面が
残ります。

```bash
open -W -n -g \
  -o /tmp/speechbridge-output.jsonl \
  --stderr /tmp/speechbridge-error.log \
  build/SpeechBridge.app \
  --args --listen --locale ja-JP --duration 30
```

結果は`/tmp/speechbridge-output.jsonl`へ1行ずつ書き込まれます。時間を限定
しない場合は`--duration`を省略し、標準入力を開いたままにしてください。

初回起動時に、マイクと音声認識の権限を許可してください。Pythonから起動する
場合は、名前付きパイプを作成して`open`の`-i`と`-o`へ渡します。

## JSONプロトコル

標準入力へ1行ずつJSONを送ります。

```json
{"command":"start","locale":"ja-JP"}
{"command":"stop"}
{"command":"quit"}
{"command":"ping"}
```

標準出力から以下のようなイベントが返ります。

```json
{"type":"status","value":"ready"}
{"type":"status","value":"listening"}
{"type":"partial","text":"こんにちは","isFinal":false}
{"type":"final","text":"こんにちは。","isFinal":true}
{"type":"error","message":"Microphone permission was denied."}
```

診断ログは標準エラーへ出力されます。
