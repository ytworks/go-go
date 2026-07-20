"""KataGo Analysis Engine のサブプロセス管理。"""
import itertools
import json
import logging
import subprocess
import threading
from typing import Callable

from app.katago.protocol import (Analysis, KatagoError, build_query,
                                 parse_response)

logger = logging.getLogger(__name__)


class KatagoEngine:
    def __init__(self, popen_factory: Callable[[], subprocess.Popen], *,
                 timeout_sec: float = 60.0) -> None:
        self._popen_factory = popen_factory
        self._timeout_sec = timeout_sec
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._ids = itertools.count(1)

    @classmethod
    def from_command(cls, command: list[str], *,
                     timeout_sec: float = 60.0) -> "KatagoEngine":
        def factory() -> subprocess.Popen:
            return subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, bufsize=1,
            )
        return cls(factory, timeout_sec=timeout_sec)

    def _ensure_proc(self) -> subprocess.Popen:
        if self._proc is None or self._proc.poll() is not None:
            logger.info("starting katago process")
            self._proc = self._popen_factory()
        return self._proc

    @staticmethod
    def _kill_quietly(proc: subprocess.Popen) -> None:
        try:
            proc.kill()
        except OSError:
            pass

    def _query_once(self, query: dict) -> dict:
        proc = self._ensure_proc()
        proc.stdin.write(json.dumps(query) + "\n")
        proc.stdin.flush()
        # ハング対策: timeout_sec 経過でプロセスを kill し、readline を EOF で解放する
        watchdog = threading.Timer(self._timeout_sec, self._kill_quietly,
                                   args=(proc,))
        watchdog.start()
        try:
            line = proc.stdout.readline()
        finally:
            watchdog.cancel()
        if not line:
            raise BrokenPipeError("katago process closed stdout")
        return json.loads(line)

    def analyze(self, moves: list[tuple[str, str]], *, max_visits: int,
                include_ownership: bool = False) -> Analysis:
        query = build_query(f"q{next(self._ids)}", moves,
                            max_visits=max_visits,
                            include_ownership=include_ownership)
        with self._lock:
            try:
                raw = self._query_once(query)
            except (BrokenPipeError, OSError, json.JSONDecodeError) as exc:
                logger.warning("katago query failed (%s); restarting", exc)
                self._restart()
                try:
                    raw = self._query_once(query)
                except (BrokenPipeError, OSError,
                        json.JSONDecodeError) as exc2:
                    self._restart()
                    raise KatagoError(
                        f"KataGo エンジンが応答しません: {exc2}") from exc2
        return parse_response(raw)

    def _restart(self) -> None:
        if self._proc is not None:
            try:
                self._proc.kill()
            except OSError:
                pass
        self._proc = None

    def close(self) -> None:
        with self._lock:
            self._restart()
