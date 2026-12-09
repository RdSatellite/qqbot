# application.py 定义顶层应用

import asyncio
import logging
import time

from app.event import Event, EventDispatcher, EventType, Handler, Inbox
from app.qq.send import Sender
from app.store.sqlite import EventLogger
from app.agent.reko.cache import RekoConceptCache


log = logging.getLogger("qqbot")

_SNAPSHOT_AGE = 7 * 24 * 3600        # 压缩 7 天前的终态事件
_SNAPSHOT_KEEP = 4                   # 只保留最近 4 条快照
_MAINTENANCE_INTERVAL = 24 * 3600    # 维护周期
_CONCEPT_CACHE_INTERVAL = 12 * 3600   # Concept Cache 同步周期


class Application:
    """Application 是程序的顶层应用，持有程序运行期需要的全部实例并负责全链路"""

    def __init__(
        self,
        sender: Sender,
        dispatcher: EventDispatcher,
        logger: EventLogger,
        concept_cache: RekoConceptCache | None = None
    ) -> None:
        self._sender = sender
        self._dispatcher = dispatcher
        self._logger = logger

        self._inbox = Inbox()
        self._closed = asyncio.Event()
        self._submit_lock = asyncio.Lock()
        self._concept_cache = concept_cache

    # --- Apis --- #

    def bind_handler(self, event_type: EventType, handler: Handler) -> None:
        """为事件类型绑定 handler"""
        self._dispatcher.register(event_type, handler)

    async def submit(self, event: Event) -> None:
        """记录并提交一条事件，非阻塞"""
        
        if self._closed.is_set():
            log.warning("Tried to submit after application has closed, drop %s", event)
            return

        async with self._submit_lock:
            if self._closed.is_set():
                return

            try:
                appended = await asyncio.to_thread(
                    self._logger.append, event
                )
            except Exception:
                # 落盘失败，大概率已经出现严重问题
                log.exception(
                    "Failed to append event log, drop event: %s",
                    event,
                )
                return

            if not appended:
                # 事实来源中已存在，视为重复投递
                log.debug("Duplicate event, drop %s", event)
                return

            self._inbox.put(event)

    def emit(self, event: Event) -> None:
        """提交一个易失事件，EventLogger 将不会对其进行处理"""

        if self._closed.is_set():
            log.debug("Application closed, drop event %s", event)
            return

        self._inbox.put(event)

    # --- Lifecycle --- #

    async def run(self) -> None:
        """启动 Sender、Dispatcher 与维护任务，并等待应用关闭"""

        self._sender.start()
        sender_task = asyncio.create_task(self._sender.run())
        pump_task = asyncio.create_task(self._dispatcher.run(self._inbox))
        maintenance_task = asyncio.create_task(self._maintenance())
        concept_cache_task = (
            asyncio.create_task(self._sync_concept_cache())
            if self._concept_cache is not None
            else None
        )

        try:
            await self._closed.wait()
        except asyncio.CancelledError:
            # Ctrl-C：先完成关闭流程，再把取消继续抛出
            await self._shutdown(sender_task, pump_task, maintenance_task, concept_cache_task)
            raise
        else:
            await self._shutdown(sender_task, pump_task, maintenance_task, concept_cache_task)

    async def close(self) -> None:
        """请求关闭"""
        self._closed.set()

    async def _shutdown(
        self,
        sender_task: asyncio.Task[None],
        pump_task: asyncio.Task[None],
        maintenance_task: asyncio.Task[None],
        concept_cache_task: asyncio.Task[None] | None,
    ) -> None:
        """停止接收、等待在飞工作、排空发送、关闭日志"""

        # 停止接收新事件
        self._closed.set()

        try:
            # 等待已经进入 submit 的事件完成落盘
            try:
                async with self._submit_lock:
                    pass
            except Exception:
                log.exception("Failed to drain submissions")

            # 停止 pump
            pump_task.cancel()
            await asyncio.gather(pump_task, return_exceptions=True)

            # 等待当前事件处理完毕，丢弃排队事件
            try:
                await self._dispatcher.close()
            except Exception:
                log.exception("Failed to close dispatcher")

            # 等待 Outbox 发送完毕
            self._sender.stop()

            # Sender 的异常不能中断 finally 的清理
            try:
                await sender_task
            except Exception:
                log.exception("Sender task failed during shutdown")

            # 等待维护任务真正结束（包括正在执行的 to_thread）
            await asyncio.gather(maintenance_task, return_exceptions=True)

            # 等待正在进行的 ConceptCache 同步结束
            if concept_cache_task is not None:
                await asyncio.gather(concept_cache_task, return_exceptions=True)
        finally:
            self._logger.close()

    # --- Maintenance --- #

    async def _maintenance(self) -> None:
        """按周期压缩快照并限制快照数量，直到应用关闭"""

        while not self._closed.is_set():
            try:
                await asyncio.to_thread(
                    self._logger.snapshot, time.time() - _SNAPSHOT_AGE
                )
                await asyncio.to_thread(
                    self._logger.prune_snapshots, _SNAPSHOT_KEEP
                )
            except Exception:
                log.exception("Event log maintenance failed")

            try:
                await asyncio.wait_for(
                    self._closed.wait(), timeout=_MAINTENANCE_INTERVAL
                )
            except TimeoutError:
                pass   

    async def _sync_concept_cache(self) -> None:
        """周期性同步 concept_cache；首次同步已在启动前完成"""

        while not self._closed.is_set():
            try:
                # 等待同步周期
                await asyncio.wait_for(
                    self._closed.wait(),
                    timeout=_CONCEPT_CACHE_INTERVAL,
                )
            except TimeoutError:
                pass

            if self._closed.is_set():
                return

            try:
                await self._concept_cache.sync()
            except Exception:
                # Cache 同步不重要，放行
                log.exception("Concept cache sync failed")
