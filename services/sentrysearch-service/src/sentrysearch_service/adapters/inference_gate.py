"""추론 직렬화 게이트 (ARCHITECTURE §4.1 / ADR-002).

모델은 프로세스에 하나만 상주하므로 추론은 단일 스레드에서 차례로 실행한다.
대기 요청이 limit을 넘으면 QueueFullError, 대기가 timeout을 넘으면 QueueTimeoutError.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor


class QueueFullError(RuntimeError):
    pass


class QueueTimeoutError(RuntimeError):
    pass


class InferenceGate:
    def __init__(self, *, limit: int, timeout_ms: int) -> None:
        self._limit = limit
        self._timeout_s = timeout_ms / 1000
        self._pending = 0
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="inference")

    @property
    def pending(self) -> int:
        return self._pending

    async def run[T](self, fn: Callable[[], T]) -> T:
        if self._pending >= self._limit:
            raise QueueFullError(f"추론 대기열이 가득 찼다 (limit={self._limit}).")
        self._pending += 1
        try:
            loop = asyncio.get_running_loop()
            future = loop.run_in_executor(self._executor, fn)
            try:
                return await asyncio.wait_for(future, timeout=self._timeout_s)
            except TimeoutError as exc:
                raise QueueTimeoutError(f"추론이 {self._timeout_s}s 안에 끝나지 않았다.") from exc
        finally:
            self._pending -= 1

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
