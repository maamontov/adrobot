# Internet Speed Tester

CLI-скрипт для замера скорости интернета: выполняет `N` последовательных HTTP
GET-запросов к указанному URL (например, к тяжёлой картинке или тестовому
payload-у) и выводит среднюю скорость в МБ/с вместе с подробной статистикой
(время, объём, медиана, мин/макс, ошибки).

Стек:

- **[Click](https://click.palletsprojects.com/)** — современный фреймворк для
  CLI: декларативные аргументы/опции, автогенерация `--help`, валидация типов.
- **[Rich](https://rich.readthedocs.io/)** — красивый и «цветной» вывод в
  консоль: панели, таблицы, прогресс-бар, иконки/эмодзи-цвета.
- **[Requests](https://requests.readthedocs.io/)** — HTTP-клиент.

---

## Структура проекта

```
.
├── speedtest.py        # основной скрипт (Click + Rich)
├── run.sh              # обёртка: создаёт .venv, ставит зависимости, запускает
├── requirements.txt    # зависимости Python
├── pyproject.toml      # метаданные проекта (PEP 621)
├── .gitignore
└── README.md
```

---

## Требования

- **Python ≥ 3.10**
- **bash** (для `run.sh`)
- Опционально: **[uv](https://docs.astral.sh/uv/)** — тогда `run.sh` создаёт
  окружение в несколько раз быстрее. Если `uv` не установлен, используется
  стандартный `python3 -m venv`.

---

## Быстрый старт

### Вариант 1 — через `run.sh` (рекомендуется)

Скрипт сам создаст `.venv` в каталоге проекта, поставит зависимости и
запустит `speedtest.py` с переданными аргументами.

```bash
# 1. выдать права на исполнение один раз
chmod +x run.sh

# 2. запустить с URL по умолчанию (Cloudflare, 100 MB payload)
./run.sh

# 3. запустить с произвольным URL
./run.sh https://example.com/big-image.jpg

# 4. посмотреть help и доступные опции
./run.sh --help

# 5. передать опции
./run.sh https://example.com/big.bin -n 5 -t 60 --no-details
```

### Вариант 2 — напрямую через Python

Сначала создайте виртуальное окружение и активируйте его, затем установите
зависимости и запустите скрипт.

#### 2.1 Стандартный `venv`

```bash
# создать окружение
python3 -m venv .venv

# активировать
source .venv/bin/activate          # Linux / macOS
# .venv\Scripts\activate           # Windows (PowerShell / cmd)

# установить зависимости
pip install --upgrade pip
pip install -r requirements.txt

# запустить
python speedtest.py
python speedtest.py https://example.com/big.jpg
python speedtest.py --help
```

Когда закончите — `deactivate`.

#### 2.2 Быстрый вариант с `uv`

```bash
# создать окружение
uv venv .venv --python python3

# активировать (опционально, можно и без активации)
source .venv/bin/activate

# установить зависимости
uv pip install -r requirements.txt

# запустить
python speedtest.py
# или без активации окружения:
.venv/bin/python speedtest.py
```

---

## Справка по CLI

```
Usage: speedtest.py [OPTIONS] [URL]

  Замер скорости загрузки с указанного (большого) URL.

  Выполняет COUNT последовательных HTTP GET-запросов к URL, замеряет время
  каждого запроса и объём полученных данных, затем выводит агрегированную
  статистику и среднюю скорость в МБ/с.

  Ответ читается потоково (iter_content), поэтому пиковое потребление памяти
  ограничено размером одного чанка (~64 КБ) вне зависимости от размера
  payload. На диск ничего не пишется.

  По умолчанию URL указывает на 100 МБ тестовый payload от Cloudflare.

  Примеры:

    python speedtest.py
    python speedtest.py https://example.com/big-image.jpg
    python speedtest.py https://example.com/big.bin -n 5 -t 60 --no-details
    python speedtest.py --new-connection -n 3

Options:
  -n, --count INTEGER RANGE    Количество последовательных запросов.
                               [default: 10; x>=1]
  -t, --timeout INTEGER RANGE  Таймаут одного запроса в секундах.  [default:
                               30; x>=1]
  --no-progress                Отключить прогресс-бар.
  --no-details                 Скрыть таблицу деталей по каждому запросу.
  --new-connection             Открывать новое TCP/TLS-соединение на каждый
                               запрос (без keep-alive).
  -V, --version                Show the version and exit.
  -h, --help                   Show this message and exit.
```

Аргумент `URL` позиционный и **необязательный**: если его не передать,
используется `https://speed.cloudflare.com/__down?bytes=104857600`
(100 МБ тестовый payload от Cloudflare).

> Заголовки опций в самом низу (`-V/--version`, `-h/--help`) Click генерирует
> сам и без отдельной строки локализации — на русский они не переводятся.

### Флаги подробнее

- **`--new-connection`** — по умолчанию все запросы идут через один
  `requests.Session`, поэтому TCP/TLS-соединение переиспользуется
  (быстрее, ближе к «прогретому» каналу). С этим флагом каждое обращение
  открывает новое соединение — полезно, чтобы замерить «холодную»
  скорость с учётом handshake.

---

## Что выводится

После прогона в консоль печатается три блока:

1. **Speed Test Results** — панель со сводкой (URL, всего запросов,
   успешных / неуспешных).
2. **Statistics** — таблица с агрегатами: суммарное время, общий объём,
   среднее/медиана/StDev времени на запрос, средний размер ответа и
   итоговая **средняя скорость в МБ/с** (жирным жёлтым).
3. **Per-request details** *(опционально)* — таблица по каждому запросу:
   код ответа, время, размер, скорость, ошибка (если была).

Все ошибки HTTP/сети/таймаута не валят скрипт: они попадают в таблицу
деталей и в счётчик «Failed», а итоговая статистика считается только по
успешным запросам.

---

## Методология

- **Режим чтения:** `stream=True` + `iter_content(chunk_size=64 KiB)`.
  Тело ответа **никогда не хранится целиком в памяти** — на диск тоже
  ничего не пишется. Пиковая RAM ≈ 64 КБ независимо от размера payload.
- **Скорость в МБ/с:** десятичная (1 МБ = 1 000 000 байт), считается как
  `bytes_received / elapsed_seconds / 1_000_000`. Если нужен двоичный
  МиБ/с — поправьте `RequestResult.speed_mbps` (`/ 1_048_576`).
- **Соединение:** по умолчанию keep-alive через `requests.Session`.
  С `--new-connection` — новое соединение на каждый запрос.
- **Что считается «успехом»:** HTTP 2xx и непустое тело. Ошибки попадают
  в таблицу деталей и счётчик `Failed`, итоговая статистика — только по
  успешным.

---

## Пример вывода

```
╭─────────────────── Internet Speed Tester v1.0.0 ───────────────────╮
│ Target:     https://example.com/big.bin                           │
│ Requests:   10   Timeout: 30s                                     │
│ Connection: reuse   Mode: stream                                  │
╰───────────────────────────────────────────────────────────────────╯
⠋ Downloading... ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 100% 0:00:12
╭───────────────────── Speed Test Results ─────────────────────╮
│             URL:  https://example.com/big.bin                │
│  Total requests:  10                                         │
│     Successful:  10                                          │
│         Failed:  0                                           │
╰──────────────────────────────────────────────────────────────╯
                  Statistics
┏━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━┓
┃              Metric      │      Value     ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━┩
│            Total time    │       1.234 s  │
│      Total downloaded    │    104.86 MB   │
│    Avg time / request    │      123.4 ms  │
│  Median time / request   │      120.1 ms  │
│  Stdev time / request    │        8.4 ms  │
│     Avg response size    │     10.49 MB   │
│ ────────────────────────  │  ────────────  │
│         Average speed    │    84.96 MB/s  │
│           Median speed   │    85.10 MB/s  │
│             Min speed    │    80.21 MB/s  │
│             Max speed    │    89.34 MB/s  │
└──────────────────────────┴────────────────┘
```

---

## Очистка

Удалить созданное окружение и кеши:

```bash
rm -rf .venv __pycache__ .ruff_cache .mypy_cache
```
