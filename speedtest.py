"""CLI-инструмент для замера скорости интернета.

Последовательно скачивает (большой) файл по указанному URL, замеряет время
каждого запроса и объём полученных данных, затем выводит агрегированную
статистику и среднюю скорость загрузки в МБ/с.

Примеры запуска:
    python speedtest.py
    python speedtest.py https://example.com/big-image.jpg
    python speedtest.py https://example.com/big.bin -n 5 -t 60
"""

from __future__ import annotations

import statistics
import sys
import time
from dataclasses import dataclass
from typing import Final

import click
import requests
from rich.console import Console
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.table import Table

__all__ = ["main"]

__version__: Final[str] = "1.0.0"

DEFAULT_URL: Final[str] = "https://speed.cloudflare.com/__down?bytes=104857600"
DEFAULT_COUNT: Final[int] = 10
DEFAULT_TIMEOUT: Final[int] = 30
CHUNK_SIZE: Final[int] = 64 * 1024

USER_AGENT: Final[str] = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

console = Console()
err_console = Console(stderr=True, style="bold red")


@dataclass(slots=True)
class RequestResult:
    """Результат одного HTTP-запроса."""

    duration: float
    size_bytes: int
    status_code: int
    error: str | None = None

    @property
    def is_successful(self) -> bool:
        return self.error is None and 200 <= self.status_code < 300

    @property
    def speed_mbps(self) -> float:
        """Скорость в мегабайтах в секунду (десятичная, 1 МБ = 1 000 000 Б)."""
        if self.duration <= 0 or self.size_bytes <= 0:
            return 0.0
        return (self.size_bytes / self.duration) / 1_000_000


class SpeedMeasurer:
    """Выполняет последовательные HTTP GET-запросы и собирает данные по времени и размеру.

    Использует потоковое чтение (iter_content), поэтому рабочий набор ограничен
    ~CHUNK_SIZE байтами вне зависимости от размера payload — тело ответа
    никогда не хранится целиком в памяти. При ``new_connection=True`` для
    каждого запроса открывается новое TCP/TLS-соединение (без keep-alive).
    """

    def __init__(
        self,
        url: str,
        count: int,
        timeout: int,
        show_progress: bool,
        new_connection: bool = False,
    ) -> None:
        self._url = url
        self._count = count
        self._timeout = timeout
        self._show_progress = show_progress
        self._new_connection = new_connection
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT})

    def _open(self) -> requests.Response:
        if self._new_connection:
            return requests.get(self._url, timeout=self._timeout, stream=True)
        return self._session.get(self._url, timeout=self._timeout, stream=True)

    def _fetch_once(self) -> RequestResult:
        start = time.perf_counter()
        received = 0
        status_code = 0
        error: str | None = None
        response: requests.Response | None = None
        try:
            response = self._open()
            response.raise_for_status()
            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                received += len(chunk)
            status_code = response.status_code
        except requests.RequestException as exc:
            error = str(exc)
            status_code = (
                getattr(getattr(exc, "response", None), "status_code", 0) or 0
            )
        finally:
            if response is not None:
                response.close()
        duration = time.perf_counter() - start
        return RequestResult(
            duration=duration,
            size_bytes=received,
            status_code=status_code,
            error=error,
        )

    def run(self) -> list[RequestResult]:
        """Выполняет заданное количество последовательных запросов."""
        results: list[RequestResult] = []
        if self._show_progress:
            with _make_progress() as progress:
                task = progress.add_task(
                    "[cyan]Downloading...", total=self._count
                )
                for _ in range(self._count):
                    results.append(self._fetch_once())
                    progress.update(task, advance=1)
        else:
            results = [self._fetch_once() for _ in range(self._count)]
        return results


def _make_progress() -> Progress:
    return Progress(
        SpinnerColumn(style="cyan"),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(complete_style="green", finished_style="bold green"),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeElapsedColumn(),
        console=console,
        transient=True,
    )


def _format_bytes(size: float) -> str:
    """Форматирует количество байт в человекочитаемом виде."""
    if size < 0:
        return "0 B"
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(size)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{value:.2f} TB"  # pragma: no cover - недостижимо


def _format_duration(seconds: float) -> str:
    """Форматирует длительность в мс или с."""
    if seconds < 1:
        return f"{seconds * 1000:.2f} ms"
    return f"{seconds:.3f} s"


def _print_results(url: str, results: list[RequestResult], *, show_details: bool) -> None:
    successful = [r for r in results if r.is_successful]
    failed = len(results) - len(successful)

    summary = Table.grid(padding=(0, 2))
    summary.add_column(style="bold cyan", justify="right")
    summary.add_column(style="white")
    summary.add_row("URL:", url)
    summary.add_row("Total requests:", str(len(results)))
    summary.add_row("Successful:", f"[green]{len(successful)}[/green]")
    summary.add_row("Failed:", f"[red]{failed}[/red]")

    console.print(
        Panel(
            summary,
            title="[bold]Speed Test Results[/bold]",
            border_style="blue",
            expand=False,
        )
    )

    if not successful:
        err_console.print("No successful requests to compute statistics from.")
        return

    durations = [r.duration for r in successful]
    sizes = [r.size_bytes for r in successful]
    speeds = [r.speed_mbps for r in successful]
    avg_speed = statistics.mean(speeds)

    stats = Table(title="Statistics", header_style="bold magenta", show_lines=False)
    stats.add_column("Metric", style="cyan", justify="right")
    stats.add_column("Value", style="green", justify="right")

    stats.add_row("Total time", f"{sum(durations):.3f} s")
    stats.add_row("Total downloaded", _format_bytes(sum(sizes)))
    stats.add_row("Avg time / request", _format_duration(statistics.mean(durations)))
    stats.add_row("Median time / request", _format_duration(statistics.median(durations)))
    stats.add_row("Stdev time / request", _format_duration(statistics.stdev(durations) if len(durations) > 1 else 0.0))
    stats.add_row("Avg response size", _format_bytes(statistics.mean(sizes)))
    stats.add_row("─" * 22, "─" * 16)
    stats.add_row(
        "[bold]Average speed[/bold]",
        f"[bold yellow]{avg_speed:.2f} MB/s[/bold yellow]",
    )
    stats.add_row("Median speed", f"{statistics.median(speeds):.2f} MB/s")
    stats.add_row("Min speed", f"{min(speeds):.2f} MB/s")
    stats.add_row("Max speed", f"{max(speeds):.2f} MB/s")

    console.print(stats)

    if show_details:
        details = Table(
            title="Per-request details",
            header_style="bold blue",
            show_lines=False,
        )
        details.add_column("#", style="dim", justify="right")
        details.add_column("Status", justify="center")
        details.add_column("Time", justify="right")
        details.add_column("Size", justify="right")
        details.add_column("Speed", justify="right")
        details.add_column("Error", style="red", overflow="fold")

        for i, r in enumerate(results, start=1):
            if r.is_successful:
                details.add_row(
                    str(i),
                    f"[green]{r.status_code}[/green]",
                    _format_duration(r.duration),
                    _format_bytes(r.size_bytes),
                    f"{r.speed_mbps:.2f} MB/s",
                    "",
                )
            else:
                details.add_row(
                    str(i),
                    f"[red]FAIL[/red]",
                    _format_duration(r.duration),
                    "-",
                    "-",
                    r.error or "Unknown error",
                )

        console.print(details)


def _print_banner(url: str, count: int, timeout: int, new_connection: bool) -> None:
    conn_label = "[yellow]fresh[/yellow]" if new_connection else "[green]reuse[/green]"
    console.print(
        Panel.fit(
            (
                "[bold cyan]Internet Speed Tester[/bold cyan]  "
                f"[dim]v{__version__}[/dim]\n"
                f"[dim]Target:     [/dim][yellow]{url}[/yellow]\n"
                f"[dim]Requests:   [/dim][green]{count}[/green]   "
                f"[dim]Timeout:[/dim] [green]{timeout}s[/green]\n"
                f"[dim]Connection: [/dim]{conn_label}   "
                f"[dim]Mode:[/dim] [cyan]stream[/cyan]"
            ),
            border_style="cyan",
        )
    )


@click.command(
    context_settings={"help_option_names": ["-h", "--help"]},
    no_args_is_help=False,
)
@click.argument(
    "url",
    metavar="[URL]",
    default=DEFAULT_URL,
    required=False,
)
@click.option(
    "-n",
    "--count",
    default=DEFAULT_COUNT,
    type=click.IntRange(min=1),
    show_default=True,
    help="Количество последовательных запросов.",
)
@click.option(
    "-t",
    "--timeout",
    default=DEFAULT_TIMEOUT,
    type=click.IntRange(min=1),
    show_default=True,
    help="Таймаут одного запроса в секундах.",
)
@click.option(
    "--no-progress",
    is_flag=True,
    help="Отключить прогресс-бар.",
)
@click.option(
    "--no-details",
    is_flag=True,
    help="Скрыть таблицу деталей по каждому запросу.",
)
@click.option(
    "--new-connection",
    is_flag=True,
    help="Открывать новое TCP/TLS-соединение на каждый запрос (без keep-alive).",
)
@click.version_option(
    __version__,
    "-V",
    "--version",
    prog_name="speedtest",
)
def main(
    url: str,
    count: int,
    timeout: int,
    no_progress: bool,
    no_details: bool,
    new_connection: bool,
) -> None:
    """Замер скорости загрузки с указанного (большого) URL.

    Выполняет COUNT последовательных HTTP GET-запросов к URL, замеряет время
    каждого запроса и объём полученных данных, затем выводит агрегированную
    статистику и среднюю скорость в МБ/с.

    Ответ читается потоково (iter_content), поэтому пиковое потребление памяти
    ограничено размером одного чанка (~64 КБ) вне зависимости от размера
    payload. На диск ничего не пишется.

    \b
    По умолчанию URL указывает на 100 МБ тестовый payload от Cloudflare.

    \b
    Примеры:
      \b
      python speedtest.py
      python speedtest.py https://example.com/big-image.jpg
      python speedtest.py https://example.com/big.bin -n 5 -t 60 --no-details
      python speedtest.py --new-connection -n 3
    """
    try:
        _print_banner(url, count, timeout, new_connection)
        measurer = SpeedMeasurer(
            url=url,
            count=count,
            timeout=timeout,
            show_progress=not no_progress,
            new_connection=new_connection,
        )
        results = measurer.run()
        _print_results(url, results, show_details=not no_details)

        if not any(r.is_successful for r in results):
            sys.exit(1)
    except KeyboardInterrupt:
        err_console.print("\n[bold yellow]Interrupted by user.[/bold yellow]")
        sys.exit(130)


if __name__ == "__main__":
    main()
