"""Tempo por fase de uma execução (C6): fila, inferência, ferramenta, verificação e espera da pessoa.

Cada fase conta tempo EXCLUSIVO: uma chamada de modelo dentro de um passo de ferramenta (piloto, visão) sai do
tempo da ferramenta e entra em inferência, então a soma das fases nunca passa do total. O relógio vive num
ContextVar da thread da execução; fora de uma execução, medir não faz nada. Só tempos, nenhum conteúdo.
"""
from __future__ import annotations

from contextlib import contextmanager
import contextvars
from functools import wraps
import time

PHASES = ("queue", "inference", "tool", "verification", "user_wait")
_CLOCK: contextvars.ContextVar = contextvars.ContextVar("phase_clock", default=None)


class PhaseClock:
    def __init__(self, queued_at: float | None = None):
        self.started = time.perf_counter()
        self.ms = dict.fromkeys(PHASES, 0.0)
        self.calls = dict.fromkeys(PHASES, 0)
        if queued_at is not None:
            self.ms["queue"] = max(0.0, (self.started - queued_at) * 1000)
            self.calls["queue"] = 1
        self._stack: list[list] = []
        self.ttft_ms: list[int] = []          # tempo até o 1º trecho de texto de cada chamada em fluxo (até 32)
        from core.run_telemetry import process_resources
        self.resources_start = process_resources()

    def enter(self, phase: str) -> None:
        self._stack.append([phase, time.perf_counter(), 0.0])

    def leave(self) -> None:
        phase, start, children = self._stack.pop()
        elapsed = (time.perf_counter() - start) * 1000
        self.ms[phase] += max(0.0, elapsed - children)
        self.calls[phase] += 1
        if self._stack:
            self._stack[-1][2] += elapsed

    def snapshot(self) -> dict:
        total = (time.perf_counter() - self.started) * 1000 + self.ms["queue"]
        measured = sum(self.ms.values())
        from core.run_telemetry import process_resources
        now = process_resources()
        resources = {"cpu_ms": max(0, now["cpu_ms"] - self.resources_start["cpu_ms"]),
                     "escopo": "processo inteiro (inclui outras threads do app)"}
        resources.update({k: now[k] for k in ("rss_mb", "pico_mb") if k in now})
        return {**{k: int(v) for k, v in self.ms.items()}, "other": int(max(0.0, total - measured)),
                "total": int(total), "calls": dict(self.calls), "ttft_ms": list(self.ttft_ms),
                "recursos": resources}

    def first_text(self, call_started: float) -> None:
        if len(self.ttft_ms) < 32:
            self.ttft_ms.append(int(max(0.0, time.perf_counter() - call_started) * 1000))


@contextmanager
def scope(clock: PhaseClock):
    token = _CLOCK.set(clock)
    try:
        yield clock
    finally:
        _CLOCK.reset(token)


@contextmanager
def measure(phase: str):
    if phase not in PHASES:
        raise ValueError("Fase desconhecida: " + phase)
    clock = _CLOCK.get()
    if clock is None:
        yield
        return
    clock.enter(phase)
    try:
        yield
    finally:
        clock.leave()


def first_text_marker():
    """-> função que, chamada a cada trecho de texto, registra só o PRIMEIRO desta chamada (TTFT)."""
    clock = _CLOCK.get()
    started, seen = time.perf_counter(), []

    def mark():
        if clock is not None and not seen:
            seen.append(True)
            clock.first_text(started)
    return mark


def timed(phase: str):
    def decorate(function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            with measure(phase):
                return function(*args, **kwargs)
        return wrapper
    return decorate
