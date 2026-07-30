#!/bin/zsh

set -u

PROJECT_DIRECTORY=${0:A:h}
PYTHON_PATH="${PROJECT_DIRECTORY}/.venv/bin/python"
AUTH_SCRIPT_PATH="${PROJECT_DIRECTORY}/twitch_auth.py"

pause_before_exit() {
  echo
  read -r "?Enterキーを押すと閉じます..."
}

echo "RoloaVTuberのTwitch認証を確認します。"
echo

if [[ ! -x "${PYTHON_PATH}" ]]; then
  echo ".venvのPythonが見つかりません:"
  echo "${PYTHON_PATH}"
  echo
  echo "先にPython仮想環境と依存ライブラリを準備してください。"
  pause_before_exit
  exit 1
fi

if [[ ! -f "${AUTH_SCRIPT_PATH}" ]]; then
  echo "twitch_auth.pyが見つかりません:"
  echo "${AUTH_SCRIPT_PATH}"
  pause_before_exit
  exit 1
fi

cd "${PROJECT_DIRECTORY}"
"${PYTHON_PATH}" "${AUTH_SCRIPT_PATH}"
AUTH_STATUS=$?

echo
if [[ "${AUTH_STATUS}" -eq 0 ]]; then
  echo "Twitch認証の準備が完了しました。"
else
  echo "Twitch認証に失敗しました。終了コード: ${AUTH_STATUS}"
fi

pause_before_exit
exit "${AUTH_STATUS}"
