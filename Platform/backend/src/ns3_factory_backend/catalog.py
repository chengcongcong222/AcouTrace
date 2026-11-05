from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from pathlib import Path
from .run_history import RunHistory
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Protocol

from .gateway import (
    GatewayFailure,
    ObservationCallback,
    WorkerGatewayResult,
    WorkerProtocolFailure,
    completed_matches_command,
)
from .wire import (
    RunRecord,
    RunResult,
    StartRunCommand,
    WorkerRunEvent,
    WorkerStarted,
)


class Gateway(Protocol):
    async def run(
        self,
        command: StartRunCommand,
        on_observation: ObservationCallback,
    ) -> WorkerGatewayResult: ...

    async def shutdown(self) -> None: ...


@dataclass(frozen=True)
class BackendFailure:
    code: str
    message: str


@dataclass(frozen=True)
class RunSnapshot:
    catalog_sequence: int
    run_id: str
    experiment_id: str
    experiment_version: str
    scenario_id: str
    scenario_version: str
    environment_asset_id: str
    environment_format_version: str
    lifecycle: str
    event_stream_complete: bool | None
    failure: BackendFailure | None
    terminal_run: RunRecord | None
    result_available: bool
    authored_definition_path: str | None
    authored_definition_sha256: str | None
    created_at: str | None = None
    history_error: str | None = None


@dataclass(frozen=True)
class FormalResultSnapshot:
    run: RunSnapshot
    result: RunResult


@dataclass
class _RunEntry:
    command: StartRunCommand
    catalog_sequence: int
    lifecycle: str = "Created"
    events: list[WorkerRunEvent] = field(default_factory=list)
    result: RunResult | None = None
    terminal_run: RunRecord | None = None
    failure: BackendFailure | None = None
    stderr_diagnostics: str = ""
    task: asyncio.Task[None] | None = None
    created_at: str | None = None
    metadata: dict = field(default_factory=dict)
    history_error: str | None = None


class CatalogError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class InMemoryRunCatalog:
    """Single-active-run P0 catalog; all state is process-local and volatile."""

    def __init__(
        self,
        gateway: Gateway,
        id_factory: Callable[[], str] | None = None,
        history_path: Path | None = None,
        metadata_provider: Callable[[str], dict] | None = None,
    ) -> None:
        self._gateway = gateway
        self._id_factory = id_factory or (
            lambda: f"run-{uuid.uuid4().hex}"
        )
        self._entries: dict[str, _RunEntry] = {}
        self._next_catalog_sequence = 1
        self._active_run_id: str | None = None
        self._pending_run_ids: list[str] = []
        self._closing = False
        self._condition = asyncio.Condition()
        self.history = RunHistory(history_path) if history_path else None
        self._metadata_provider = metadata_provider or (lambda _id: {})
        if self.history:
            from .wire import WorkerCompleted
            for value in self.history.load():
                command = StartRunCommand.model_validate(value['command'])
                events = [WorkerRunEvent.model_validate(e) for e in value['events']]
                if any(e.run_id != command.run_id or int(e.sequence) != i + 1 for i, e in enumerate(events)):
                    raise ValueError('Run history events are inconsistent')
                terminal = RunRecord.model_validate(value['terminal_run']) if value['terminal_run'] else None
                result = RunResult.model_validate(value['result']) if value['result'] else None
                lifecycle = value['lifecycle']
                failure = BackendFailure(**value['failure']) if value['failure'] else None
                if lifecycle == 'Completed':
                    completed = WorkerCompleted(schema_version=1, type='WorkerCompleted', run=terminal, result=result)
                    if not completed_matches_command(completed, command):
                        raise ValueError('Run history terminal identity is inconsistent')
                elif lifecycle in {'Created', 'Running'}:
                    lifecycle, result, terminal = 'Failed', None, None
                    failure = BackendFailure('Interrupted', '服务曾中断，本次运行未完成；可按原配置重新运行。')
                elif lifecycle != 'Failed' or result is not None:
                    raise ValueError('Run history lifecycle is inconsistent')
                self._entries[command.run_id] = _RunEntry(command=command,
                    catalog_sequence=value['catalog_sequence'], lifecycle=lifecycle, events=events,
                    terminal_run=terminal, result=result, failure=failure,
                    created_at=value.get('created_at'), metadata=value.get('metadata', {}))
            self._next_catalog_sequence = max(self.history.next_sequence(),
                max((e.catalog_sequence + 1 for e in self._entries.values()), default=1))

    def metadata(self):
        return {key: entry.metadata for key, entry in self._entries.items()}

    def restored_executions(self):
        return {key: entry.command.execution.model_copy(deep=True) for key, entry in self._entries.items()}

    def _record(self, entry):
        metadata = {**entry.metadata, **self._metadata_provider(entry.command.run_id)}
        return dict(command=entry.command.model_dump(mode='json'), catalog_sequence=entry.catalog_sequence,
            lifecycle=entry.lifecycle, events=[e.model_dump(mode='json') for e in entry.events],
            terminal_run=entry.terminal_run.model_dump(mode='json') if entry.terminal_run else None,
            result=entry.result.model_dump(mode='json') if entry.result else None,
            failure=vars(entry.failure) if entry.failure else None, created_at=entry.created_at, metadata=metadata)

    async def _save(self, entries, *, required=False):
        if self.history is None:
            return
        try:
            await asyncio.to_thread(self.history.save_many, [self._record(e) for e in entries])
            for entry in entries:
                entry.history_error = None
        except Exception:
            for entry in entries:
                entry.history_error = '保存失败，请检查磁盘空间；重启前请重试保存。'
            if required:
                raise CatalogError('HistoryUnavailable', '运行记录无法保存，尚未启动实验。')

    async def retry_archive(self, run_id):
        async with self._condition:
            entry = self._find(run_id)
            if entry.lifecycle not in {'Completed', 'Failed'}:
                raise CatalogError('RunNotReady', '请等待运行结束。')
            await self._save([entry], required=True)

    async def delete(self, run_ids, group_ids=()):
        async with self._condition:
            entries = [self._find(run_id) for run_id in set(run_ids)]
            if any(e.lifecycle not in {'Completed', 'Failed'} or e.command.run_id == self._active_run_id
                   or e.command.run_id in self._pending_run_ids for e in entries):
                raise CatalogError('RunNotReady', '所选记录含正在运行或排队的实验，本次未删除任何记录。')
            if self.history:
                await asyncio.to_thread(self.history.delete, run_ids, group_ids)
            for run_id in run_ids:
                self._entries.pop(run_id, None)
            self._condition.notify_all()

    async def create(
        self,
        command_factory: Callable[[str], StartRunCommand],
    ) -> RunSnapshot:
        return (await self.create_batch((command_factory,)))[0]

    async def create_batch(
        self,
        command_factories: tuple[Callable[[str], StartRunCommand], ...],
        before_start: Callable[[tuple[StartRunCommand, ...]], None] | None = None,
    ) -> tuple[RunSnapshot, ...]:
        """Atomically admit one run or an A/B pair to the SAME worker owner.

        Factories must be side-effect-free and receive only an identity, never
        derive scientific randomness from it. Validate all commands before
        publishing any member. Durable group publication belongs to the group
        service, not this volatile catalog.
        """
        async with self._condition:
            if self._closing:
                raise CatalogError("BackendUnavailable", "The backend is shutting down.")
            if not 1 <= len(command_factories) <= 8:
                raise CatalogError("InvalidRequest", "Sequential batch supports 1–8 Runs.")
            if self._active_run_id is not None or self._pending_run_ids:
                raise CatalogError(
                    "BackendBusy", "The P0 backend already has an active Run."
                )
            staged: dict[str, _RunEntry] = {}
            for offset, factory in enumerate(command_factories):
                run_id = self._id_factory()
                if run_id in self._entries or run_id in staged:
                    raise CatalogError("AlreadyExists", "Generated RunId already exists.")
                command = factory(run_id).model_copy(deep=True)
                if command.run_id != run_id:
                    raise CatalogError("InvalidRequest", "Command RunId does not match allocation.")
                staged[run_id] = _RunEntry(command=command,
                    catalog_sequence=self._next_catalog_sequence + offset,
                    created_at=datetime.now(timezone.utc).isoformat())
            if before_start is not None:
                before_start(tuple(entry.command.model_copy(deep=True) for entry in staged.values()))
            await self._save(list(staged.values()), required=True)
            self._entries.update(staged)
            self._next_catalog_sequence += len(staged)
            self._pending_run_ids.extend(staged)
            created = tuple(self._snapshot(entry) for entry in staged.values())
            self._start_next_locked()
            return created

    def _start_next_locked(self) -> None:
        if self._closing or self._active_run_id is not None or not self._pending_run_ids:
            return
        run_id = self._pending_run_ids.pop(0)
        entry = self._entries[run_id]
        self._active_run_id = run_id
        entry.task = asyncio.create_task(self._execute(run_id, entry))

    async def cancel_pending(self, run_id: str) -> RunSnapshot:
        """Never cancel an admitted active Worker; group status owns Canceled."""
        async with self._condition:
            entry = self._find(run_id)
            if run_id not in self._pending_run_ids:
                raise CatalogError("RunNotPending", "Only a queued member can be canceled.")
            self._pending_run_ids.remove(run_id)
            entry.lifecycle = "Failed"
            entry.failure = BackendFailure("CanceledBeforeStart", "Queued Run canceled before execution.")
            await self._save([entry])
            self._condition.notify_all()
            return self._snapshot(entry)

    async def wait_terminal(self, run_id: str) -> RunSnapshot:
        async with self._condition:
            await self._condition.wait_for(
                lambda: self._find(run_id).lifecycle in {"Completed", "Failed"}
            )
            return self._snapshot(self._find(run_id))

    async def get(self, run_id: str) -> RunSnapshot:
        async with self._condition:
            return self._snapshot(self._find(run_id))

    async def captured_command(self, run_id: str) -> StartRunCommand:
        """Independent control-plane copy; never mutate or restart the old entry."""
        async with self._condition:
            return self._find(run_id).command.model_copy(deep=True)

    async def get_result(self, run_id: str) -> RunResult:
        async with self._condition:
            entry = self._find(run_id)
            if entry.lifecycle in {"Created", "Running"}:
                raise CatalogError(
                    "RunNotReady", "The Run has not completed yet."
                )
            if entry.lifecycle == "Failed":
                raise CatalogError("RunFailed", "The Run did not produce a result.")
            assert entry.result is not None
            return entry.result

    async def list_runs(self) -> tuple[RunSnapshot, ...]:
        async with self._condition:
            return tuple(
                self._snapshot(entry)
                for entry in self._entries.values()
            )

    async def list_results(self) -> tuple[FormalResultSnapshot, ...]:
        async with self._condition:
            return tuple(
                FormalResultSnapshot(self._snapshot(entry), entry.result)
                for entry in self._entries.values()
                if entry.lifecycle == "Completed" and entry.result is not None
            )

    async def shutdown(self) -> None:
        """Stop accepting work and release every active worker owned by the app."""
        async with self._condition:
            self._closing = True
            for run_id in self._pending_run_ids:
                entry = self._entries[run_id]
                entry.lifecycle = "Failed"
                entry.failure = BackendFailure("Interrupted", "Backend stopped before execution.")
            self._pending_run_ids.clear()
            await self._save(list(self._entries.values()))
            self._condition.notify_all()
        shutdown = getattr(self._gateway, "shutdown", None)
        if shutdown is not None:
            await shutdown()
        async with self._condition:
            tasks = [
                entry.task
                for entry in self._entries.values()
                if entry.task is not None and not entry.task.done()
            ]
        if not tasks:
            return
        done, pending = await asyncio.wait(tasks, timeout=2.0)
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            if not task.cancelled():
                task.exception()

    async def validate_cursor(self, run_id: str, cursor: int) -> None:
        async with self._condition:
            entry = self._find(run_id)
            latest = self._latest(entry)
            if cursor > latest:
                raise CatalogError(
                    "InvalidRequest",
                    "Last-Event-ID is beyond the latest RunEventSequence.",
                )

    async def stream_after(
        self, run_id: str, cursor: int
    ) -> AsyncIterator[WorkerRunEvent]:
        current = cursor
        while True:
            async with self._condition:
                entry = self._find(run_id)
                latest = self._latest(entry)
                if current > latest:
                    raise CatalogError(
                        "InvalidRequest",
                        "Run event cursor advanced beyond the latest sequence.",
                    )
                backlog = [
                    event for event in entry.events if int(event.sequence) > current
                ]
                terminal = entry.lifecycle in {"Completed", "Failed"}
                if not backlog and terminal:
                    return
                if not backlog:
                    await self._condition.wait()
                    continue
            for event in backlog:
                current = int(event.sequence)
                yield event

    async def _execute(self, run_id: str, entry: _RunEntry) -> None:
        async with self._condition:
            if self._closing:
                entry.lifecycle = "Failed"
                entry.failure = BackendFailure("Interrupted", "Backend stopped before execution.")
                if self._active_run_id == run_id:
                    self._active_run_id = None
                self._condition.notify_all()
                return
            entry.lifecycle = "Running"
            self._condition.notify_all()

        async def observe(message: WorkerStarted | WorkerRunEvent) -> None:
            if isinstance(message, WorkerRunEvent):
                async with self._condition:
                    expected = len(entry.events) + 1
                    if int(message.sequence) != expected:
                        raise CatalogError(
                            "WorkerProtocolFailure",
                            "Worker event sequence is not contiguous.",
                        )
                    entry.events.append(message)
                    self._condition.notify_all()

        try:
            outcome = await self._gateway.run(entry.command, observe)
            async with self._condition:
                entry.stderr_diagnostics = outcome.stderr_diagnostics
                if outcome.completed is not None:
                    if not completed_matches_command(outcome.completed, entry.command):
                        raise WorkerProtocolFailure(
                            "WorkerCompleted identity does not match captured Run inputs"
                        )
                    entry.lifecycle = "Completed"
                    entry.terminal_run = outcome.completed.run
                    entry.result = outcome.completed.result
                else:
                    assert outcome.failed is not None
                    entry.lifecycle = "Failed"
                    entry.terminal_run = outcome.failed.run
                    entry.failure = BackendFailure(
                        "RunFailed", outcome.failed.error.message
                    )
                self._condition.notify_all()
        except asyncio.CancelledError:
            async with self._condition:
                entry.lifecycle = "Failed"
                entry.failure = BackendFailure("Interrupted", "Worker task interrupted.")
                self._condition.notify_all()
            raise
        except GatewayFailure as error:
            async with self._condition:
                entry.lifecycle = "Failed"
                entry.failure = BackendFailure(error.code, str(error))
                entry.stderr_diagnostics = getattr(
                    self._gateway, "last_stderr_diagnostics", ""
                )
                self._condition.notify_all()
        except Exception:
            async with self._condition:
                entry.lifecycle = "Failed"
                entry.failure = BackendFailure(
                    "WorkerProcessFailure",
                    "The backend could not complete the worker process.",
                )
                self._condition.notify_all()
        finally:
            async with self._condition:
                await self._save([entry])
                if self._active_run_id == run_id:
                    self._active_run_id = None
                self._start_next_locked()
                self._condition.notify_all()

    def _find(self, run_id: str) -> _RunEntry:
        entry = self._entries.get(run_id)
        if entry is None:
            raise CatalogError("NotFound", "Run was not found.")
        return entry

    @staticmethod
    def _latest(entry: _RunEntry) -> int:
        return int(entry.events[-1].sequence) if entry.events else 0

    @staticmethod
    def _snapshot(entry: _RunEntry) -> RunSnapshot:
        complete = (
            entry.terminal_run.event_stream_complete
            if entry.terminal_run is not None
            else None
        )
        return RunSnapshot(
            catalog_sequence=entry.catalog_sequence,
            run_id=entry.command.run_id,
            experiment_id=entry.command.preset.experiment_id,
            experiment_version=entry.command.preset.definition_version,
            scenario_id=entry.command.preset.scenario_id,
            scenario_version=entry.command.preset.definition_version,
            environment_asset_id=entry.command.environment.asset_id,
            environment_format_version=(
                entry.command.environment.asset_format_version
            ),
            lifecycle=entry.lifecycle,
            event_stream_complete=complete,
            failure=entry.failure,
            terminal_run=entry.terminal_run,
            result_available=(
                entry.lifecycle == "Completed" and entry.result is not None
            ),
            authored_definition_path=entry.command.authored_definition_path,
            authored_definition_sha256=entry.command.authored_definition_sha256,
            created_at=entry.created_at,
            history_error=entry.history_error,
        )
