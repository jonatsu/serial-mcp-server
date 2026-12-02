"""In-memory state for serial connections and script runs."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import anyio.to_thread

from serial_mcp_server import config
from serial_mcp_server.config import Settings
from serial_mcp_server.port.connection import SerialConnection, stop_connections
from serial_mcp_server.script.results import RunResult
from serial_mcp_server.script.runner import ScriptRunner

logger = logging.getLogger("serial_mcp_server")


@dataclass
class ScriptRun:
    """One active or recently finished script run."""

    run_id: str
    connection_id: str
    started_at: float
    runner: ScriptRunner
    result: RunResult | None = None
    result_path: Path | None = None
    finished_at: float | None = None
    finished: threading.Event = field(default_factory=threading.Event)


class ScriptJobs:
    """Track connection claims and the process's most recent script runs."""

    # Finished runs kept for the whole process, across all connections. A twenty-first finish evicts the
    # oldest run, and ``serial.script.status`` and ``serial.script.cancel`` then answer ``not_found`` for its
    # run_id. Its result file, if one was written, stays on disk. Nothing is kept across a server restart.
    _MAX_FINISHED = 20

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._claims: dict[str, str] = {}
        self._active: dict[str, ScriptRun] = {}
        self._finished: OrderedDict[str, ScriptRun] = OrderedDict()

    def claim(self, connection_id: str, runner: ScriptRunner) -> tuple[ScriptRun | None, str | None]:
        """Atomically claim a connection or return the id of its current owner."""
        with self._lock:
            existing_id = self._claims.get(connection_id)
            if existing_id is not None:
                return None, existing_id
            run = ScriptRun(uuid.uuid4().hex, connection_id, time.monotonic(), runner)
            self._claims[connection_id] = run.run_id
            self._active[run.run_id] = run
            return run, None

    def active_for_connection(self, connection_id: str) -> ScriptRun | None:
        """Return the active run that owns *connection_id*, if any."""
        with self._lock:
            run_id = self._claims.get(connection_id)
            return self._active.get(run_id) if run_id is not None else None

    def find(self, run_id: str) -> ScriptRun | None:
        """Return an active or retained finished run by id."""
        with self._lock:
            return self._active.get(run_id) or self._finished.get(run_id)

    def latest_for_connection(self, connection_id: str) -> ScriptRun | None:
        """Return the active run or newest retained finished run for a connection."""
        with self._lock:
            run_id = self._claims.get(connection_id)
            if run_id is not None:
                return self._active.get(run_id)
            return next(
                (run for run in reversed(self._finished.values()) if run.connection_id == connection_id),
                None,
            )

    def watch(self, run: ScriptRun, on_finish: Callable[[], None]) -> None:
        """Wait for a runner off-thread, clean up, then release its claim."""
        watcher = threading.Thread(
            target=self._watch,
            args=(run, on_finish),
            name=f"serial-script-watch-{run.run_id[:8]}",
            daemon=True,
        )
        watcher.start()

    def _watch(self, run: ScriptRun, on_finish: Callable[[], None]) -> None:
        try:
            run.runner.join()
        except Exception:
            logger.warning("Waiting for script run %s failed.", run.run_id, exc_info=True)
        try:
            on_finish()
        except Exception:
            logger.warning("Script run %s cleanup failed.", run.run_id, exc_info=True)
        finally:
            self.finish(run.run_id)

    def finish(self, run_id: str) -> ScriptRun | None:
        """Release a completed run's claim and retain its result."""
        with self._lock:
            run = self._active.pop(run_id, None)
            if run is None:
                return self._finished.get(run_id)
            if self._claims.get(run.connection_id) == run_id:
                del self._claims[run.connection_id]
            run.result = run.runner.result
            run.result_path = run.runner.result_path
            run.finished_at = time.monotonic()
            self._finished[run_id] = run
            while len(self._finished) > self._MAX_FINISHED:
                self._finished.popitem(last=False)
            run.finished.set()
            return run

    def release_unstarted(self, run_id: str) -> None:
        """Release a claim when setup fails before the runner has started."""
        with self._lock:
            run = self._active.pop(run_id, None)
            if run is None:
                return
            if self._claims.get(run.connection_id) == run_id:
                del self._claims[run.connection_id]
            run.finished_at = time.monotonic()
            run.finished.set()

    def cancel_all(self) -> None:
        """Request cancellation of every active run without waiting for completion."""
        with self._lock:
            runs = tuple(self._active.values())
        for run in runs:
            try:
                run.runner.cancel()
            except Exception:
                logger.warning("Could not cancel script run %s during shutdown.", run.run_id, exc_info=True)


class ConnectionLimitReached(Exception):
    """The server holds ``max_connections`` connections; the server reports it as ``limit_reached``."""


class SerialState:
    """Shared connection and script state used by all tool handlers.

    Connection registry mutations happen on the event loop thread. ScriptJobs
    uses a lock because its runner watchers finish on background threads.
    Reader threads synchronize their buffer and serial-port access separately.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings: Settings = settings if settings is not None else config.load({})
        self.connections: dict[str, SerialConnection] = {}
        # Opens that passed the connection limit and hold a slot while their port opens; see ``connection_slot``.
        self._opening = 0
        self.script_jobs = ScriptJobs()

    def generate_id(self) -> str:
        return f"s{uuid.uuid4().hex[:8]}"

    def get_connection(self, connection_id: str) -> SerialConnection:
        if connection_id not in self.connections:
            raise KeyError(
                f"Unknown connection_id: {connection_id}. "
                "Call serial.connections.list to see active connections."
            )
        return self.connections[connection_id]

    def _limit_reached(self) -> ConnectionLimitReached:
        return ConnectionLimitReached(
            f"Maximum connections ({self.settings.max_connections}) reached. "
            "Close a connection first. Set SERIAL_MCP_MAX_CONNECTIONS to adjust."
        )

    @contextmanager
    def connection_slot(self) -> Iterator[None]:
        """Hold one of the ``max_connections`` slots while a port opens, and release it afterwards.

        Raises ``ConnectionLimitReached`` before anything opens when open connections and opens in progress fill every slot,
        because opening a port can toggle DTR and RTS and reset the device. Opens in progress count, so two
        concurrent opens at the limit cannot both reach the port. Like every registry change, it runs on the event
        loop thread, so the counter needs no lock.
        """
        if len(self.connections) + self._opening >= self.settings.max_connections:
            raise self._limit_reached()
        self._opening += 1
        try:
            yield
        finally:
            self._opening -= 1

    def add_connection(self, conn: SerialConnection) -> None:
        if len(self.connections) >= self.settings.max_connections:
            raise self._limit_reached()
        self.connections[conn.connection_id] = conn

    def remove_connection(self, connection_id: str) -> SerialConnection:
        if connection_id not in self.connections:
            raise KeyError(
                f"Unknown connection_id: {connection_id}. "
                "Call serial.connections.list to see active connections."
            )
        return self.connections.pop(connection_id)

    async def shutdown(self) -> None:
        """Cancel script runs, then stop all readers, writers, and open serial ports.

        The joins are abandoned when the caller's scope is cancelled, so a shutdown deadline can end the
        wait; the thread still finishes stopping the connections.
        """
        self.script_jobs.cancel_all()
        conns = list(self.connections.values())
        self.connections.clear()
        await anyio.to_thread.run_sync(stop_connections, conns, abandon_on_cancel=True)
