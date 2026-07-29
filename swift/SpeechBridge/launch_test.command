#!/bin/zsh

set -euo pipefail

PROJECT_DIRECTORY=${0:A:h}
APP_PATH="${PROJECT_DIRECTORY}/build/SpeechBridge.app"
BUILD_SCRIPT="${PROJECT_DIRECTORY}/scripts/build_app.sh"
DURATION_SECONDS=30
TEMP_DIRECTORY=$(mktemp -d /tmp/roloavt-speechbridge.XXXXXX)
OUTPUT_PATH="${TEMP_DIRECTORY}/output.jsonl"
ERROR_PATH="${TEMP_DIRECTORY}/error.log"
TAIL_PID=""

cleanup() {
  if [[ -n "${TAIL_PID}" ]]; then
    kill "${TAIL_PID}" 2>/dev/null || true
    wait "${TAIL_PID}" 2>/dev/null || true
  fi
  rm -f "${OUTPUT_PATH}" "${ERROR_PATH}"
  rmdir "${TEMP_DIRECTORY}" 2>/dev/null || true
}

pause_before_exit() {
  echo
  read -r "?Enterキーを押すと閉じます..."
}

trap cleanup EXIT
trap 'echo; echo "テストを中断しました。"; pause_before_exit; exit 130' INT TERM

echo "RoloaVT SpeechBridge マイクテスト"
echo

if [[ ! -x "${APP_PATH}/Contents/MacOS/SpeechBridge" ]]; then
  echo "SpeechBridgeがまだビルドされていないため、先にビルドします。"
  if ! "${BUILD_SCRIPT}"; then
    echo
    echo "SpeechBridgeのビルドに失敗しました。"
    pause_before_exit
    exit 1
  fi
  echo
fi

touch "${OUTPUT_PATH}" "${ERROR_PATH}"

echo "${DURATION_SECONDS}秒間、日本語音声を文字起こしします。"
echo "マイクへ向かって話してください。"
echo

tail -n +1 -f "${OUTPUT_PATH}" &
TAIL_PID=$!

set +e
open -W -n -g \
  -o "${OUTPUT_PATH}" \
  --stderr "${ERROR_PATH}" \
  "${APP_PATH}" \
  --args \
  --listen \
  --locale ja-JP \
  --duration "${DURATION_SECONDS}"
OPEN_STATUS=$?
set -e

sleep 1
kill "${TAIL_PID}" 2>/dev/null || true
wait "${TAIL_PID}" 2>/dev/null || true
TAIL_PID=""

echo
if [[ "${OPEN_STATUS}" -eq 0 ]]; then
  echo "文字起こしテストが終了しました。"
else
  echo "SpeechBridgeの起動に失敗しました。終了コード: ${OPEN_STATUS}"
fi

if [[ -s "${ERROR_PATH}" ]]; then
  echo
  echo "エラーログ:"
  sed -n '1,120p' "${ERROR_PATH}"
fi

pause_before_exit
exit "${OPEN_STATUS}"
