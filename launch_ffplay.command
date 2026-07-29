#!/bin/zsh

set -u

STREAM_URL="http://127.0.0.1:8200/stream.webm"
FFPLAY_PATH=$(command -v ffplay || true)

pause_before_exit() {
  echo
  read -r "?Enterキーを押すと閉じます..."
}

echo "RoloaVTuber 映像・音声プレビュー"
echo "接続先: ${STREAM_URL}"
echo

if [[ -z "${FFPLAY_PATH}" ]]; then
  echo "ffplayが見つかりません。FFmpegをインストールしてください。"
  pause_before_exit
  exit 1
fi

"${FFPLAY_PATH}" \
  -hide_banner \
  -fflags nobuffer \
  -flags low_delay \
  -window_title "RoloaVTuber Preview" \
  "${STREAM_URL}"
FFPLAY_STATUS=$?

echo
if [[ "${FFPLAY_STATUS}" -eq 0 ]]; then
  echo "プレビューを終了しました。"
else
  echo "プレビューを開始できませんでした。終了コード: ${FFPLAY_STATUS}"
  echo "Pythonサーバーが8200番ポートで起動しているか確認してください。"
fi

pause_before_exit
exit "${FFPLAY_STATUS}"
