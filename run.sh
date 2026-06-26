#!/usr/bin/env bash
# -----------------------------------------------------------------------------
# Запускатор Internet Speed Tester.
#
# Создаёт локальное виртуальное окружение в ./.venv при первом запуске,
# устанавливает необходимые Python-зависимости из requirements.txt, затем
# пробрасывает все аргументы в speedtest.py внутри этого окружения.
#
# Использование:
#   ./run.sh                              # замер по URL по умолчанию
#   ./run.sh https://example.com/big.jpg  # замер по произвольному URL
#   ./run.sh --help                       # показать help скрипта
#   ./run.sh --no-progress -n 3           # проброс произвольных флагов
# -----------------------------------------------------------------------------

set -euo pipefail

# --- определяем путь к скрипту ----------------------------------------------
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &> /dev/null && pwd)"
cd "${SCRIPT_DIR}"

VENV_DIR="${SCRIPT_DIR}/.venv"
REQUIREMENTS_FILE="${SCRIPT_DIR}/requirements.txt"
PYTHON_BIN="${PYTHON_BIN:-python3}"

# --- выбираем лучший доступный инструмент для venv -------------------------
create_venv() {
    if command -v uv >/dev/null 2>&1; then
        echo "[run.sh] Создаю виртуальное окружение через uv в ${VENV_DIR}"
        uv venv "${VENV_DIR}" --python "${PYTHON_BIN}"
    else
        echo "[run.sh] Создаю виртуальное окружение через venv в ${VENV_DIR}"
        "${PYTHON_BIN}" -m venv "${VENV_DIR}"
    fi
}

install_deps() {
    if [ ! -f "${REQUIREMENTS_FILE}" ]; then
        echo "[run.sh] requirements.txt не найден по ${REQUIREMENTS_FILE}" >&2
        exit 1
    fi

    if command -v uv >/dev/null 2>&1; then
        echo "[run.sh] Устанавливаю зависимости через uv pip"
        uv pip install \
            --python "${VENV_DIR}/bin/python" \
            -r "${REQUIREMENTS_FILE}"
    else
        echo "[run.sh] Устанавливаю зависимости через pip"
        "${VENV_DIR}/bin/python" -m pip install --upgrade pip --quiet
        "${VENV_DIR}/bin/pip" install -r "${REQUIREMENTS_FILE}"
    fi
}

# --- первичная инициализация окружения при первом запуске --------------------
if [ ! -x "${VENV_DIR}/bin/python" ]; then
    create_venv
    install_deps
fi

# --- пробрасываем все CLI-аргументы в speedtest.py --------------------------
exec "${VENV_DIR}/bin/python" "${SCRIPT_DIR}/speedtest.py" "$@"
