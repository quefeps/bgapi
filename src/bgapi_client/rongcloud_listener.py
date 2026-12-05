from __future__ import annotations

import asyncio
import inspect
import json
import queue
import random
import ssl
import struct
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable
from typing import Any

from .models import DirectMessage, GroupMessage
from .rongcloud_transport import (
    RongCloudTransport,
    RongCloudTransportError,
    _as_bytes,
    _field_int,
    _message_type,
    _parse_puback,
    _publish_frame,
    _direct_publish_frame,
    _publish_object_frame,
    _utf,
    _validate_group,
    _validate_user,
    _validate_text,
)

GroupMessageCallback = Callable[[GroupMessage], None]
DirectMessageCallback = Callable[[DirectMessage], None]
ChatMessage = GroupMessage | DirectMessage
MAX_MESSAGE_CONTENT_BYTES = 1024 * 1024
MAX_MENTIONS = 1000


class _Subscription:
    __slots__ = ("token", "callback", "group_ids", "user_ids", "include_self", "kind")

    def __init__(
        self,
        token: int,
        callback: Callable[[Any], None],
        *,
        group_ids: set[str] | None,
        user_ids: set[str] | None,
        include_self: bool,
        kind: str,
    ):
        self.token = token
        self.callback = callback
        self.group_ids = group_ids
        self.user_ids = user_ids
        self.include_self = include_self
        self.kind = kind


class RongCloudListener:
    """Maintain one RongCloud WebSocket and route group/private messages.

    RongCloud allows one active IM session per token.  A listener therefore owns
    the connection for its account and sends through that same socket.  Group
    and direct listeners attach subscriptions to the same listener; do not run
    separate sockets for the same account.

    The legacy constructor ``RongCloudListener(transport, callback)`` still
    registers a group subscription, so existing callers keep working.
    """

    __slots__ = (
        "_transport", "_subscriptions", "_next_subscription", "_backlog",
        "_timeout", "_poll_interval", "_sync_time", "_min_sent_at", "_query_id",
        "_seen", "_seen_order", "_callback_queue", "_dispatch_thread",
        "_dispatch_stop", "_stop", "_thread", "_ws", "_ws_lock", "_send_lock",
        "_connected", "_pending", "_pending_lock", "_last_error", "_last_ping",
    )

    def __init__(
        self,
        transport: RongCloudTransport,
        callback: Callable[[Any], None] | None = None,
        *,
        group_ids: int | str | Iterable[int | str] | None = None,
        user_ids: int | str | Iterable[int | str] | None = None,
        include_self: bool = True,
        backlog: bool = False,
        timeout: float = 15.0,
        poll_interval: float = 1.0,
    ):
        if callback is not None and not callable(callback):
            raise TypeError("callback must be callable")
        if callback is not None and inspect.iscoroutinefunction(callback):
            raise TypeError(
                "async callbacks must be registered with account.group.async_listen "
                "or account.direct.async_listen"
            )
        self._transport = transport
        self._subscriptions: dict[int, _Subscription] = {}
        self._next_subscription = 0
        self._backlog = bool(backlog)
        self._timeout = max(1.0, float(timeout))
        self._poll_interval = max(0.5, float(poll_interval))
        now_ms = int(time.time() * 1000)
        self._sync_time = 0 if self._backlog else now_ms - 1000
        self._min_sent_at = 0 if self._backlog else now_ms - 60_000
        self._query_id = 1
        self._seen: set[str] = set()
        self._seen_order: deque[str] = deque()
        self._callback_queue: queue.Queue[tuple[Callable[[Any], None], ChatMessage] | None] = queue.Queue()
        self._dispatch_thread: threading.Thread | None = None
        self._dispatch_stop = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._ws: Any = None
        self._ws_lock = threading.RLock()
        self._send_lock = threading.Lock()
        self._connected = threading.Event()
        self._pending: dict[int, tuple[threading.Event, dict[str, Any]]] = {}
        self._pending_lock = threading.Lock()
        self._last_error: BaseException | None = None
        self._last_ping = 0.0
        if callback is not None:
            kind = "direct" if user_ids is not None and group_ids is None else "group"
            self.add_subscription(
                callback,
                group_ids=group_ids,
                user_ids=user_ids,
                include_self=include_self,
                kind=kind,
            )

    def add_subscription(
        self,
        callback: Callable[[Any], None],
        *,
        group_ids: int | str | Iterable[int | str] | None = None,
        user_ids: int | str | Iterable[int | str] | None = None,
        include_self: bool = True,
        kind: str | None = None,
    ) -> int:
        if not callable(callback):
            raise TypeError("callback must be callable")
        if inspect.iscoroutinefunction(callback):
            raise TypeError("async callbacks must be registered with an async_listen method")
        groups = _normalize_group_ids(group_ids)
        users = _normalize_user_ids(user_ids)
        if kind is None:
            if users is not None and groups is None:
                kind = "direct"
            elif groups is not None and users is None:
                kind = "group"
            else:
                kind = "both"
        if kind not in ("group", "direct", "both"):
            raise ValueError("kind must be group, direct, or both")
        token = self._next_subscription
        self._next_subscription += 1
        self._subscriptions[token] = _Subscription(
            token,
            callback,
            group_ids=groups,
            user_ids=users,
            include_self=bool(include_self),
            kind=kind,
        )
        return token

    def remove_subscription(self, token: int) -> None:
        self._subscriptions.pop(token, None)

    def attach_group(
        self,
        callback: GroupMessageCallback,
        *,
        group_ids: int | str | Iterable[int | str] | None = None,
        include_self: bool = True,
    ) -> "GroupMessageSubscription":
        token = self.add_subscription(
            callback,
            group_ids=group_ids,
            include_self=include_self,
            kind="group",
        )
        return GroupMessageSubscription(self, token)

    def attach_direct(
        self,
        callback: DirectMessageCallback,
        *,
        user_ids: int | str | Iterable[int | str] | None = None,
        include_self: bool = True,
    ) -> "DirectMessageSubscription":
        token = self.add_subscription(
            callback,
            user_ids=user_ids,
            include_self=include_self,
            kind="direct",
        )
        return DirectMessageSubscription(self, token)

    @property
    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    @property
    def is_connected(self) -> bool:
        return self._connected.is_set()

    @property
    def last_error(self) -> BaseException | None:
        with self._ws_lock:
            return self._last_error

    def start(self) -> None:
        if self.is_running:
            return
        self._stop.clear()
        self._callback_queue = queue.Queue()
        self._start_dispatcher()
        self._thread = threading.Thread(
            target=self._run,
            name=f"bmg-rong-listener-{getattr(self._transport, '_uid', 'account')}",
            daemon=True,
        )
        self._thread.start()

    def _start_dispatcher(self) -> None:
        thread = self._dispatch_thread
        if thread is not None and thread.is_alive():
            return
        self._dispatch_stop.clear()
        self._dispatch_thread = threading.Thread(
            target=self._dispatch_loop,
            name=f"bmg-rong-callback-{getattr(self._transport, '_uid', 'account')}",
            daemon=True,
        )
        self._dispatch_thread.start()

    def _dispatch_loop(self) -> None:
        while not self._dispatch_stop.is_set():
            try:
                item = self._callback_queue.get(timeout=0.25)
            except queue.Empty:
                continue
            try:
                if item is None or self._dispatch_stop.is_set():
                    return
                callback, message = item
                try:
                    callback(message)
                except Exception as exc:
                    self._set_error(exc)
            finally:
                self._callback_queue.task_done()

    def stop(self, timeout: float | None = 5.0) -> None:
        self._stop.set()
        self._dispatch_stop.set()
        with self._ws_lock:
            ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass
        self._fail_pending("listener stopped")
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)
        dispatch = self._dispatch_thread
        if dispatch is not None and dispatch is not threading.current_thread():
            try:
                self._callback_queue.put_nowait(None)
            except queue.Full:
                pass
            dispatch.join(timeout)
        self._connected.clear()

    def join(self, timeout: float | None = None) -> None:
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)

    def wait_connected(self, timeout: float | None = None) -> bool:
        """Block until the socket is connected or ``timeout`` expires."""
        return self._connected.wait(timeout)

    async def async_stop(self) -> None:
        await asyncio.to_thread(self.stop)

    def _set_error(self, exc: BaseException) -> None:
        with self._ws_lock:
            self._last_error = exc

    def _deliver(self, message: ChatMessage) -> None:
        if not self._accept(message):
            return
        for subscription in tuple(self._subscriptions.values()):
            if self._matches(subscription, message):
                self._callback_queue.put((subscription.callback, message))

    def _accept(self, message: ChatMessage) -> bool:
        sent_at = int(message.sent_at or 0)
        if (
            not self._backlog
            and self._min_sent_at
            and sent_at >= 1_000_000_000_000
            and sent_at < self._min_sent_at
        ):
            return False

        if isinstance(message, GroupMessage):
            conversation = message.group_id
        else:
            conversation = message.conversation_id
        key = message.message_uid
        if not key:
            key = (
                f"{conversation}|{message.sender_id}|{sent_at}|"
                f"{message.object_name}|{json.dumps(message.content, sort_keys=True, default=str)}"
            )
        if key in self._seen:
            return False
        self._seen.add(key)
        self._seen_order.append(key)
        while len(self._seen_order) > 4096:
            self._seen.discard(self._seen_order.popleft())

        if sent_at:
            self._sync_time = max(self._sync_time, sent_at)
        return True

    @staticmethod
    def _matches(subscription: _Subscription, message: ChatMessage) -> bool:
        if not subscription.include_self and message.is_self:
            return False
        if isinstance(message, GroupMessage):
            if subscription.kind not in ("group", "both"):
                return False
            return (
                subscription.group_ids is None
                or message.group_id in subscription.group_ids
            )
        if subscription.kind not in ("direct", "both"):
            return False
        return (
            subscription.user_ids is None
            or message.conversation_id in subscription.user_ids
        )

    def send_text(
        self,
        group_id: str,
        text: str,
        *,
        ext_content: dict[str, str] | None = None,
        mentions: Iterable[int | str] | None = None,
        mention_all: bool = False,
        mentioned_content: str | None = None,
        timeout: float = 10.0,
    ) -> Any:
        target = _validate_group(group_id)
        return self._send_chat(
            target,
            _validate_text(text),
            topic="pgMsgP",
            direct=False,
            ext_content=ext_content,
            mentions=mentions,
            mention_all=mention_all,
            mentioned_content=mentioned_content,
            timeout=timeout,
        )

    def send_direct_text(
        self,
        user_id: str,
        text: str,
        *,
        ext_content: dict[str, str] | None = None,
        timeout: float = 10.0,
    ) -> Any:
        target = _validate_user(user_id)
        return self._send_chat(
            target,
            _validate_text(text),
            topic="ppMsgP",
            direct=True,
            ext_content=ext_content,
            timeout=timeout,
        )

    def send_object(
        self,
        target: str,
        object_name: str,
        content: dict[str, Any],
        *,
        topic: str,
        direct: bool,
        timeout: float = 10.0,
    ) -> Any:
        """Send a lower-level RongCloud object through the shared socket."""

        validated_target = _validate_user(target) if direct else _validate_group(target)
        return self._send_chat(
            validated_target,
            "",
            topic=topic,
            direct=direct,
            object_name=object_name,
            content=content,
            timeout=timeout,
        )

    def _send_chat(
        self,
        target: str,
        message: str,
        *,
        topic: str,
        direct: bool,
        ext_content: dict[str, str] | None = None,
        mentions: Iterable[int | str] | None = None,
        mention_all: bool = False,
        mentioned_content: str | None = None,
        object_name: str | None = None,
        content: dict[str, Any] | None = None,
        timeout: float = 10.0,
    ) -> Any:
        from .transport import DirectMessageResult, GroupMessageResult

        if not self._connected.wait(max(1.0, float(timeout or self._timeout))):
            raise RongCloudTransportError(
                "RongCloud listener is not connected",
                **({"user_id": target} if direct else {"group_id": target}),
                code="NOT_CONNECTED",
            )

        message_id = random.randint(1, 65535)
        event = threading.Event()
        outcome: dict[str, Any] = {}
        with self._pending_lock:
            self._pending[message_id] = (event, outcome)
        try:
            with self._send_lock:
                if object_name is not None:
                    frame = _publish_object_frame(
                        topic,
                        target,
                        object_name,
                        dict(content or {}),
                        message_id,
                    )
                else:
                    frame = (
                        _direct_publish_frame(target, message, message_id, ext_content)
                        if direct
                        else _publish_frame(
                            target,
                            message,
                            message_id,
                            ext_content,
                            mentions=mentions,
                            mention_all=mention_all,
                            mentioned_content=mentioned_content,
                        )
                    )
                self._write(frame)
            if not event.wait(max(1.0, float(timeout or self._timeout))):
                raise RongCloudTransportError(
                    "timed out waiting for RongCloud PubAck",
                    **({"user_id": target} if direct else {"group_id": target}),
                    code="TIMEOUT",
                )
            if outcome.get("event") != "success":
                raise RongCloudTransportError(
                    str(outcome.get("message") or "RongCloud send failed"),
                    **({"user_id": target} if direct else {"group_id": target}),
                    code=str(outcome.get("code") or "SEND_FAILED"),
                )
            raw = {
                "transport": "rongcloud",
                "topic": topic,
                "message_id": message_id,
                "status": outcome.get("status"),
            }
            if direct:
                return DirectMessageResult(
                    user_id=target,
                    message_uid=outcome.get("message_uid"),
                    timestamp=outcome.get("timestamp"),
                    raw=raw,
                )
            return GroupMessageResult(
                group_id=target,
                message_uid=outcome.get("message_uid"),
                timestamp=outcome.get("timestamp"),
                raw=raw,
            )
        finally:
            with self._pending_lock:
                self._pending.pop(message_id, None)

    def _run(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            try:
                self._connect_and_read()
                backoff = 1.0
            except Exception as exc:
                with self._ws_lock:
                    self._last_error = exc
            if self._stop.is_set():
                break
            if self._stop.wait(backoff):
                break
            backoff = min(backoff * 2.0, 30.0)

    def _connect_and_read(self) -> None:
        try:
            import websocket
        except ImportError as exc:
            raise RongCloudTransportError(
                "The RongCloud listener requires websocket-client. Install it "
                "with `pip install bgapi-client[social]`."
            ) from exc

        token = self._transport._resolve_token()
        device_id = self._transport._resolve_device_id()
        uid = self._transport._resolve_uid()
        server = self._transport._resolve_server(token)
        url = self._transport._websocket_url(server, token, device_id, uid)

        sslopt: dict[str, Any] = {}
        if not self._transport.verify_ssl:
            sslopt = {"cert_reqs": ssl.CERT_NONE, "check_hostname": False}

        ws = websocket.create_connection(
            url,
            timeout=self._timeout,
            sslopt=sslopt or None,
        )
        try:
            ws.settimeout(1.0)
            self._transport._expect_connack(ws)
            with self._ws_lock:
                self._ws = ws
                self._last_error = None
            self._connected.set()
            self._last_ping = time.monotonic()
            self._send_query(ws, uid)
            last_poll = time.monotonic()
            while not self._stop.is_set():
                now = time.monotonic()
                if now - self._last_ping >= 30.0:
                    self._safe_send(ws, b"\xC0")
                    self._last_ping = now
                if now - last_poll >= self._poll_interval:
                    self._send_query(ws, uid)
                    last_poll = now
                try:
                    raw = ws.recv()
                except Exception as exc:
                    if _is_timeout(exc):
                        continue
                    raise
                data = _as_bytes(raw)
                if not data:
                    continue
                if not self._handle_frame(ws, data):
                    break
        finally:
            self._connected.clear()
            with self._ws_lock:
                if self._ws is ws:
                    self._ws = None
            try:
                ws.close()
            except Exception:
                pass

    def _send_query(self, ws: Any, uid: str) -> None:
        query_id = self._query_id
        self._query_id = 1 if query_id >= 65535 else query_id + 1
        payload = (
            _field_int(1, self._sync_time)
            + _field_int(2, 0)
            + _field_int(3, 1)
            + _field_int(4, 1)
        )
        frame = (
            bytes([0x52])
            + _utf("pullMsg")
            + _utf(uid)
            + struct.pack(">H", query_id)
            + payload
        )
        self._safe_send(ws, frame)

    def _handle_frame(self, ws: Any, data: bytes) -> bool:
        kind = _message_type(data)
        if kind == 3:
            self._handle_publish(ws, data)
        elif kind == 4:
            self._handle_puback(data)
        elif kind == 6:
            self._handle_query_ack(ws, data)
        elif kind == 14:
            return False
        return True

    def _handle_publish(self, ws: Any, data: bytes) -> None:
        try:
            date, topic, target, message_id, payload = _parse_publish(data)
        except Exception as exc:
            with self._ws_lock:
                self._last_error = exc
            return
        self._safe_send(ws, bytes([0x40]) + struct.pack(">H", message_id))
        # ``s_ntf`` and other delivery topics are not chat messages.
        if topic not in ("pgMsgP", "ppMsgP"):
            return
        try:
            if payload[:1] == b"\x0a":
                proto = _decode_downstream(payload)
            else:
                proto = _decode_upstream(payload)
        except Exception as exc:
            with self._ws_lock:
                self._last_error = exc
            return
        message = _to_chat_message(proto, topic, target, date, self._transport._uid)
        if message is None:
            return
        self._deliver(message)

    def _handle_puback(self, data: bytes) -> None:
        message_id, status, timestamp, message_uid = _parse_puback(data)
        if message_id is None:
            return
        with self._pending_lock:
            pending = self._pending.get(message_id)
        if pending is None:
            return
        event, outcome = pending
        if status not in (0, None):
            outcome.update(event="error", code=str(status), message=f"status {status}")
        else:
            outcome.update(
                event="success",
                status=status,
                timestamp=timestamp,
                message_uid=message_uid,
            )
        event.set()

    def _handle_query_ack(self, ws: Any, data: bytes) -> None:
        message_id = int.from_bytes(data[1:3], "big") if len(data) >= 3 else 1
        self._safe_send(ws, bytes([0x70]) + struct.pack(">H", message_id))
        payload = data[9:] if len(data) > 9 else b""
        try:
            fields = _pb_fields(payload)
        except Exception as exc:
            with self._ws_lock:
                self._last_error = exc
            return
        for raw_message in fields.get(1, []):
            if not isinstance(raw_message, (bytes, bytearray)):
                continue
            try:
                proto = _decode_downstream(bytes(raw_message))
            except Exception:
                continue
            message = _to_chat_message(
                proto, None, proto.get("group_id") or "", 0, self._transport._uid
            )
            if message is None:
                continue
            self._deliver(message)

    def _write(self, data: bytes) -> None:
        with self._ws_lock:
            ws = self._ws
        if ws is None or not self._connected.is_set():
            raise RongCloudTransportError(
                "RongCloud listener is not connected",
                code="NOT_CONNECTED",
            )
        ws.send_binary(data)

    def _safe_send(self, ws: Any, data: bytes) -> None:
        try:
            ws.send_binary(data)
        except Exception:
            pass

    def _fail_pending(self, message: str) -> None:
        with self._pending_lock:
            pending = list(self._pending.values())
        for event, outcome in pending:
            outcome.update(event="error", code="STOPPED", message=message)
            event.set()


class MessageSubscription:
    """Handle returned by a listener subscription.

    ``stop()`` removes only this callback.  The shared RongCloud socket stays
    open while another group/direct subscription is still attached.
    """

    __slots__ = ("_listener", "_token")

    def __init__(self, listener: RongCloudListener, token: int | None = None):
        self._listener = listener
        self._token = token

    @property
    def is_running(self) -> bool:
        return self._listener.is_running

    @property
    def is_connected(self) -> bool:
        return self._listener.is_connected

    @property
    def last_error(self) -> BaseException | None:
        return self._listener.last_error

    def wait_connected(self, timeout: float | None = None) -> bool:
        return self._listener.wait_connected(timeout)

    def stop(self, timeout: float | None = 5.0) -> None:
        if self._token is not None:
            self._listener.remove_subscription(self._token)
            self._token = None
            if not self._listener._subscriptions:
                self._listener.stop(timeout)
        else:
            self._listener.stop(timeout)

    def join(self, timeout: float | None = None) -> None:
        self._listener.join(timeout)

    async def async_stop(self) -> None:
        await asyncio.to_thread(self.stop)

    def __enter__(self) -> "MessageSubscription":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.stop()


class GroupMessageSubscription(MessageSubscription):
    """Handle returned by ``account.group.listen``."""


class DirectMessageSubscription(MessageSubscription):
    """Handle returned by ``account.direct.listen``."""


def async_listen(
    group_api: Any,
    callback: Callable[[GroupMessage], Any],
    *,
    group_ids: int | str | Iterable[int | str] | None = None,
    include_self: bool = True,
    backlog: bool = False,
    poll_interval: float = 1.0,
) -> GroupMessageSubscription:
    """Start a listener and route group messages to an async callback.

    The listener runs in its own daemon thread. Coroutine callbacks are
    scheduled on the current event loop; regular callbacks run on the
    listener's callback worker thread.
    """
    loop = asyncio.get_running_loop()
    is_coroutine = inspect.iscoroutinefunction(callback)

    def dispatch(message: GroupMessage) -> None:
        if is_coroutine:
            asyncio.run_coroutine_threadsafe(callback(message), loop)
        else:
            callback(message)

    return group_api.listen(
        dispatch,
        group_ids=group_ids,
        include_self=include_self,
        backlog=backlog,
        poll_interval=poll_interval,
    )


def async_listen_direct(
    direct_api: Any,
    callback: Callable[[DirectMessage], Any],
    *,
    user_ids: int | str | Iterable[int | str] | None = None,
    include_self: bool = True,
    backlog: bool = False,
    poll_interval: float = 1.0,
) -> DirectMessageSubscription:
    """Start a private-message listener whose callback may be async."""
    loop = asyncio.get_running_loop()
    is_coroutine = inspect.iscoroutinefunction(callback)

    def dispatch(message: DirectMessage) -> None:
        if is_coroutine:
            asyncio.run_coroutine_threadsafe(callback(message), loop)
        else:
            callback(message)

    return direct_api.listen(
        dispatch,
        user_ids=user_ids,
        include_self=include_self,
        backlog=backlog,
        poll_interval=poll_interval,
    )


def _normalize_group_ids(
    group_ids: int | str | Iterable[int | str] | None,
) -> set[str] | None:
    if group_ids is None:
        return None
    if isinstance(group_ids, (str, int)):
        return {_validate_group(group_ids)}
    return {_validate_group(group_id) for group_id in group_ids}


def _normalize_user_ids(
    user_ids: int | str | Iterable[int | str] | None,
) -> set[str] | None:
    if user_ids is None:
        return None
    if isinstance(user_ids, (str, int)):
        return {_validate_user(user_ids)}
    return {_validate_user(user_id) for user_id in user_ids}


def _parse_publish(data: bytes) -> tuple[int, str, str, int, bytes]:
    pos = 1
    date = int.from_bytes(data[pos:pos + 4], "big")
    pos += 4
    topic, pos = _read_utf(data, pos)
    target, pos = _read_utf(data, pos)
    message_id = int.from_bytes(data[pos:pos + 2], "big")
    pos += 2
    return date, topic, target, message_id, data[pos:]


def _read_utf(data: bytes, pos: int) -> tuple[str, int]:
    length = int.from_bytes(data[pos:pos + 2], "big")
    pos += 2
    value = data[pos:pos + length].decode("utf-8", "replace")
    return value, pos + length


def _pb_fields(data: bytes) -> dict[int, list[Any]]:
    fields: dict[int, list[Any]] = {}
    pos = 0
    while pos < len(data):
        key, pos = _read_varint(data, pos)
        number = key >> 3
        wire = key & 7
        if wire == 0:
            value, pos = _read_varint(data, pos)
        elif wire == 2:
            length, pos = _read_varint(data, pos)
            value = data[pos:pos + length]
            pos += length
        elif wire == 1:
            value = data[pos:pos + 8]
            pos += 8
        elif wire == 5:
            value = data[pos:pos + 4]
            pos += 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
        fields.setdefault(number, []).append(value)
    return fields


def _read_varint(data: bytes, pos: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while pos < len(data):
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7
    raise ValueError("truncated protobuf varint")


def _first(fields: dict[int, list[Any]], number: int, default: Any = None) -> Any:
    values = fields.get(number)
    return values[0] if values else default


def _decode_downstream(data: bytes) -> dict[str, Any]:
    fields = _pb_fields(data)
    content = _first(fields, 5, b"")
    target_id = _decode_text(_first(fields, 3, b""))
    return {
        "from_user_id": _decode_text(_first(fields, 1, b"")),
        "type": _first(fields, 2, 0),
        # Kept as group_id for wire compatibility; private conversations use
        # the same field for the peer user ID.
        "group_id": target_id,
        "target_id": target_id,
        "classname": _decode_text(_first(fields, 4, b"")),
        "content": bytes(content) if isinstance(content, (bytes, bytearray)) else b"",
        "data_time": _first(fields, 6, 0),
        "status": _first(fields, 7, 0),
        "extra": _first(fields, 8, 0),
        "msg_id": _decode_text(_first(fields, 9, b"")),
        "direction": _first(fields, 10, 0),
    }


def _decode_upstream(data: bytes) -> dict[str, Any]:
    fields = _pb_fields(data)
    content = _first(fields, 3, b"")
    return {
        "session_id": _first(fields, 1, 0),
        "classname": _decode_text(_first(fields, 2, b"")),
        "content": bytes(content) if isinstance(content, (bytes, bytearray)) else b"",
        "push_text": _decode_text(_first(fields, 4, b"")),
        "app_data": _decode_text(_first(fields, 5, b"")),
    }


def _decode_text(value: Any) -> str:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", "replace")
    return str(value or "")


def _to_chat_message(
    proto: dict[str, Any],
    topic: str | None,
    target: str,
    date: int,
    uid: str,
) -> ChatMessage | None:
    conversation_type = int(proto.get("type") or 0)
    if conversation_type == 1 or topic == "ppMsgP":
        return _to_direct_message(proto, topic or "ppMsgP", target, date, uid)
    if conversation_type == 3 or topic == "pgMsgP":
        return _to_group_message(proto, topic or "pgMsgP", target, date, uid)
    return None


def _parse_message_content(raw_content: Any) -> dict[str, Any] | None:
    """Parse a bounded JSON object; never execute or evaluate content."""

    if not raw_content:
        return None
    try:
        raw = bytes(raw_content)
    except (TypeError, ValueError):
        return None
    if len(raw) > MAX_MESSAGE_CONTENT_BYTES:
        return None
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _to_direct_message(
    proto: dict[str, Any],
    topic: str,
    target: str,
    date: int,
    uid: str,
) -> DirectMessage | None:
    classname = str(proto.get("classname") or "")
    conversation_id = str(proto.get("group_id") or target or "")
    if not conversation_id:
        return None
    content = _parse_message_content(proto.get("content"))
    sender_id = str(proto.get("from_user_id") or uid or "")
    text = content.get("content") if classname == "RC:TxtMsg" and content else None
    sent_at = proto.get("data_time") or (date * 1000 if date else None)
    if sent_at:
        sent_at = int(sent_at)
        if 0 < sent_at < 1_000_000_000_000:
            sent_at *= 1000
    return DirectMessage(
        conversation_id=conversation_id,
        sender_id=sender_id,
        target_id=conversation_id,
        object_name=classname,
        text=str(text) if text is not None else None,
        content=content,
        message_uid=proto.get("msg_id") or None,
        sent_at=sent_at or None,
        is_self=bool(sender_id and sender_id == str(uid)),
        raw={
            "topic": topic,
            "target_id": target,
            "date": date,
            "proto": proto,
        },
    )


def _to_group_message(
    proto: dict[str, Any],
    topic: str,
    target: str,
    date: int,
    uid: str,
) -> GroupMessage | None:
    classname = str(proto.get("classname") or "")
    group_id = str(proto.get("group_id") or target or "")
    if not group_id:
        return None
    content = _parse_message_content(proto.get("content"))
    sender_id = str(proto.get("from_user_id") or uid or "")
    text = content.get("content") if classname == "RC:TxtMsg" and content else None
    mention_all = False
    mentioned_user_ids: tuple[str, ...] = ()
    if isinstance(content, dict):
        info = content.get("mentionedInfo")
        if isinstance(info, dict):
            mention_all = int(info.get("type") or 0) == 1
            ids = info.get("userIdList") or []
            if isinstance(ids, (list, tuple)):
                mentioned_user_ids = tuple(str(value) for value in ids[:MAX_MENTIONS])
    sent_at = proto.get("data_time") or (date * 1000 if date else None)
    if sent_at:
        sent_at = int(sent_at)
        if 0 < sent_at < 1_000_000_000_000:
            sent_at *= 1000
    return GroupMessage(
        group_id=group_id,
        sender_id=sender_id,
        object_name=classname,
        text=str(text) if text is not None else None,
        content=content,
        message_uid=proto.get("msg_id") or None,
        sent_at=sent_at or None,
        is_self=bool(sender_id and sender_id == str(uid)),
        mentioned_user_ids=mentioned_user_ids,
        mention_all=mention_all,
        raw={
            "topic": topic,
            "target_id": target,
            "date": date,
            "proto": proto,
        },
    )


def _is_timeout(exc: BaseException) -> bool:
    return type(exc).__name__ in ("WebSocketTimeoutException", "TimeoutError")
