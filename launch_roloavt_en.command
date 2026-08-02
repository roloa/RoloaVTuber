#!/bin/zsh

set -u

PROJECT_DIRECTORY=${0:A:h}
PYTHON_PATH="${PROJECT_DIRECTORY}/.venv/bin/python"
MAIN_PATH="${PROJECT_DIRECTORY}/main.py"

pause_before_exit() {
  echo
  read -r "?Enterキーを押すと閉じます..."
}

echo "RoloaVTuberを英語音声認識で起動します。"
echo "音声認識ロケール: en-US"
echo "プロジェクト: ${PROJECT_DIRECTORY}"
echo

if [[ ! -x "${PYTHON_PATH}" ]]; then
  echo ".venvのPythonが見つかりません:"
  echo "${PYTHON_PATH}"
  echo
  echo "先にPython仮想環境と依存ライブラリを準備してください。"
  pause_before_exit
  exit 1
fi

if [[ ! -f "${MAIN_PATH}" ]]; then
  echo "main.pyが見つかりません:"
  echo "${MAIN_PATH}"
  pause_before_exit
  exit 1
fi

cd "${PROJECT_DIRECTORY}"
"${PYTHON_PATH}" "${MAIN_PATH}" --locale en-US
ROLOAVT_STATUS=$?

echo
if [[ "${ROLOAVT_STATUS}" -eq 0 ]]; then
  echo "RoloaVTuberを終了しました。"
else
  echo "RoloaVTuberがエラーで終了しました。終了コード: ${ROLOAVT_STATUS}"
  echo "すでに8200番ポートで起動していないか確認してください。"
fi

pause_before_exit
exit "${ROLOAVT_STATUS}"
