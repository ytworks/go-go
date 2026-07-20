import json

import pytest

from app.katago.engine import KatagoEngine
from app.katago.protocol import KatagoError


class FakeStdin:
    def __init__(self, owner):
        self.owner = owner

    def write(self, line: str) -> None:
        query = json.loads(line)
        self.owner.received.append(query)
        self.owner.pending.append(self.owner.responder(query))

    def flush(self) -> None:
        pass


class FakeStdout:
    def __init__(self, owner):
        self.owner = owner

    def readline(self) -> str:
        if self.owner.killed or not self.owner.pending:
            return ""  # EOF = プロセス死亡を模擬
        return json.dumps(self.owner.pending.pop(0)) + "\n"


class FakeProc:
    """katago analysis の stdin/stdout を模擬。responder(query)->response。"""

    def __init__(self, responder):
        self.responder = responder
        self.received: list[dict] = []
        self.pending: list[dict] = []
        self.stdin = FakeStdin(self)
        self.stdout = FakeStdout(self)
        self.killed = False

    def poll(self):
        return 1 if self.killed else None

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return 0


def echo_responder(query: dict) -> dict:
    return {"id": query["id"],
            "rootInfo": {"scoreLead": 1.5, "winrate": 0.6},
            "moveInfos": [{"move": "Q16", "scoreLead": 1.5, "winrate": 0.6,
                           "visits": 10, "pv": ["Q16"]}]}


def test_analyze_returns_parsed_analysis():
    engine = KatagoEngine(lambda: FakeProc(echo_responder))
    analysis = engine.analyze([("b", "Q16")], max_visits=10)
    assert analysis.score_lead == 1.5
    assert analysis.candidates[0].move == "Q16"


def test_analyze_restarts_dead_process_and_retries():
    procs: list[FakeProc] = []

    def factory():
        proc = FakeProc(echo_responder)
        procs.append(proc)
        return proc

    engine = KatagoEngine(factory)
    engine.analyze([("b", "Q16")], max_visits=10)
    procs[0].kill()  # プロセス死亡を模擬
    analysis = engine.analyze([("w", "D4")], max_visits=10)
    assert len(procs) == 2  # 再起動された
    assert analysis.winrate == 0.6


def test_analyze_raises_katago_error_on_engine_error_response():
    def error_responder(query: dict) -> dict:
        return {"id": query["id"], "error": "illegal move"}

    engine = KatagoEngine(lambda: FakeProc(error_responder))
    with pytest.raises(KatagoError):
        engine.analyze([("b", "Z99")], max_visits=10)


def test_analyze_wraps_repeated_process_death_in_katago_error():
    """再起動後の再試行も失敗した場合、生の OSError ではなく KatagoError。"""

    def dead_factory():
        proc = FakeProc(echo_responder)
        proc.killed = True  # 常に即死
        return proc

    engine = KatagoEngine(dead_factory)
    with pytest.raises(KatagoError):
        engine.analyze([("b", "Q16")], max_visits=10)


def test_analyze_times_out_hung_process():
    import threading

    class HangingStdout:
        def __init__(self, owner):
            self.owner = owner

        def readline(self) -> str:
            # kill されるまでブロックし、kill されたら EOF を返す
            self.owner.dead.wait(timeout=5)
            return ""

    class HangingProc:
        def __init__(self):
            self.dead = threading.Event()
            self.stdin = type("W", (), {
                "write": lambda *_: None, "flush": lambda *_: None})()
            self.stdout = HangingStdout(self)

        def poll(self):
            return 1 if self.dead.is_set() else None

        def kill(self):
            self.dead.set()

        def wait(self, timeout=None):
            return 0

    engine = KatagoEngine(HangingProc, timeout_sec=0.05)
    with pytest.raises(KatagoError):
        engine.analyze([("b", "Q16")], max_visits=10)
