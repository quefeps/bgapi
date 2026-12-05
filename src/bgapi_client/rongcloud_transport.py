from __future__ import annotations

import asyncio
import json
import os
import random
import ssl
import struct
import time
from collections.abc import Callable, Iterable, Mapping
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

import requests

from .media import image_content, voice_content
from .transport import DirectMessageResult, GroupMessageResult, RecallResult

if TYPE_CHECKING:
    from .account import BmgAccount


DEFAULT_RONG_APP_KEY = "y745wfm8yg89v"
DEFAULT_SDK_VERSION = "2.5.3"
NAVI_CALLBACK = "getServerEndpoint"


class RongCloudTransportError(RuntimeError):
    """RongCloud transport could not authenticate or publish a message."""

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        group_id: str | None = None,
        user_id: str | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.group_id = group_id
        self.user_id = user_id


class RongCloudTransport:
    """Pure-Python RongCloud group/private sender.

    This transport obtains the RongCloud token and device identity from a
    logged-in :class:`~bgapi_client.BmgAccount`, resolves the RongCloud WebSocket
    endpoint through the token's navi host, and publishes a group or private text message
    with the RongCloud RMTP wire format.

    No Android device, emulator, Frida, or local Blockman app is required.
    """

    __slots__ = (
        "_account", "app_key", "device_id", "token", "timeout", "verify_ssl",
        "sdk_version", "_uid", "_listener",
    )

    def __init__(
        self,
        account: "BmgAccount",
        *,
        app_key: str | None = None,
        token: str | None = None,
        device_id: str | None = None,
        timeout: float = 15.0,
        verify_ssl: bool = True,
        sdk_version: str = DEFAULT_SDK_VERSION,
    ):
        self._account = account
        self.app_key = app_key or os.getenv("BMG_RONG_APP_KEY") or DEFAULT_RONG_APP_KEY
        self.device_id = device_id
        self.token = token
        self.timeout = max(1.0, float(timeout))
        self.verify_ssl = bool(verify_ssl)
        self.sdk_version = sdk_version
        self._uid = str(getattr(account, "uid", "") or "")
        self._listener: Any = None

    def send_text(
        self,
        group_id: str,
        text: str,
        *,
        ext_content: Mapping[str, str] | None = None,
        mentions: Iterable[int | str] | None = None,
        mention_all: bool = False,
        mentioned_content: str | None = None,
        timeout: float = 10.0,
    ) -> GroupMessageResult:
        """Send a group message; optionally mention users or the whole group.

        The text itself should contain the visible ``@Name`` tokens. ``mentions``
        adds the RongCloud ``mentionedInfo`` metadata that makes the client
        highlight and notify those users.
        """
        target = _validate_group(group_id)
        message = _validate_text(text)
        return self._send_target(
            target,
            message,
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
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        """Send a private text message to one Blockman user."""
        target = _validate_user(user_id)
        message = _validate_text(text)
        return self._send_target(
            target,
            message,
            topic="ppMsgP",
            direct=True,
            ext_content=ext_content,
            timeout=timeout,
        )

    def send_image(
        self,
        group_id: str,
        image_url: str,
        *,
        preview: bytes | bytearray | str | None = None,
        thumbnail: bytes | bytearray | str | None = None,
        width: int | None = None,
        height: int | None = None,
        is_full: bool = False,
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> GroupMessageResult:
        """Send an image message to a group.

        ``image_url`` is a hosted HTTP(S) image. ``preview`` may be raw bytes
        or Base64 and is stored in the message's inline Base64 preview field.
        ``thumbnail`` is a compatibility alias. No local file is read and no
        URL is fetched by the wrapper.
        """

        target = _validate_group(group_id)
        payload = image_content(
            image_url,
            preview=preview,
            thumbnail=thumbnail,
            width=width,
            height=height,
            is_full=is_full,
            extra=json.dumps(dict(ext_content), separators=(",", ":"), ensure_ascii=False)
            if ext_content
            else None,
        )
        return self._send_target(
            target,
            "",
            topic="pgMsgP",
            direct=False,
            object_name="RC:ImgMsg",
            content=payload,
            timeout=timeout,
        )

    def send_direct_image(
        self,
        user_id: str,
        image_url: str,
        *,
        preview: bytes | bytearray | str | None = None,
        thumbnail: bytes | bytearray | str | None = None,
        width: int | None = None,
        height: int | None = None,
        is_full: bool = False,
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        """Send an image message to one user."""

        target = _validate_user(user_id)
        payload = image_content(
            image_url,
            preview=preview,
            thumbnail=thumbnail,
            width=width,
            height=height,
            is_full=is_full,
            extra=json.dumps(dict(ext_content), separators=(",", ":"), ensure_ascii=False)
            if ext_content
            else None,
        )
        return self._send_target(
            target,
            "",
            topic="ppMsgP",
            direct=True,
            object_name="RC:ImgMsg",
            content=payload,
            timeout=timeout,
        )

    def send_voice(
        self,
        group_id: str,
        voice_url: str,
        *,
        duration: int,
        codec: str = "aac",
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> GroupMessageResult:
        """Send a high-quality voice message to a group."""

        target = _validate_group(group_id)
        payload = voice_content(
            voice_url,
            duration=duration,
            codec=codec,
            extra=json.dumps(dict(ext_content), separators=(",", ":"), ensure_ascii=False)
            if ext_content
            else None,
        )
        return self._send_target(
            target,
            "",
            topic="pgMsgP",
            direct=False,
            object_name="RC:HQVCMsg",
            content=payload,
            timeout=timeout,
        )

    def send_direct_voice(
        self,
        user_id: str,
        voice_url: str,
        *,
        duration: int,
        codec: str = "aac",
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        """Send a high-quality voice message to one user."""

        target = _validate_user(user_id)
        payload = voice_content(
            voice_url,
            duration=duration,
            codec=codec,
            extra=json.dumps(dict(ext_content), separators=(",", ":"), ensure_ascii=False)
            if ext_content
            else None,
        )
        return self._send_target(
            target,
            "",
            topic="ppMsgP",
            direct=True,
            object_name="RC:HQVCMsg",
            content=payload,
            timeout=timeout,
        )

    def send_group_notification(
        self,
        group_id: str,
        operation: str,
        *,
        data: str = "{}",
        message: str = "",
        operator_user_id: str | None = None,
        extra: str | None = None,
        forged: bool = False,
        timeout: float = 10.0,
    ) -> GroupMessageResult:
        """Publish a forged ``RC:GrpNtf`` notification.

        **Security research only. Do not use this to impersonate staff,
        owners, or administrators.** The tested Blockman client renders these
        notifications for non-admin senders. This publishes the notification;
        it does not perform the group action named by ``operation``.
        ``operator_user_id`` and any nickname in ``data`` are unverified
        client metadata, not server-authenticated identity.

        Reported to the vendor as of ``12/02/27 05:47pm EST``. Remove this
        helper once the server/client behavior is patched.
        """

        if not forged:
            raise ValueError(
                "send_group_notification is an explicitly unsafe research "
                "feature; pass forged=True to acknowledge that"
            )
        target = _validate_group(group_id)
        op = str(operation).strip()
        if not op:
            raise ValueError("operation must not be empty")
        if len(op) > 64:
            raise ValueError("operation is too long")
        payload_data = str(data)
        if len(payload_data.encode("utf-8")) > 16_384:
            raise ValueError("notification data is too large")
        body = str(message)
        if len(body.encode("utf-8")) > 4096:
            raise ValueError("notification message is too long")
        operator = str(operator_user_id or self._resolve_uid()).strip()
        if not operator.isdigit() or int(operator) <= 0:
            raise ValueError("operator_user_id must be a positive numeric ID")
        payload = {
            "operatorUserId": operator,
            "operation": op,
            "data": payload_data,
            "message": body,
        }
        if extra is not None:
            payload["extra"] = str(extra)[:4096]
        return self._send_target(
            target,
            "",
            topic="pgMsgP",
            direct=False,
            object_name="RC:GrpNtf",
            content=payload,
            timeout=timeout,
        )

    async def async_send_group_notification(self, group_id: str, operation: str, **kwargs: Any) -> GroupMessageResult:
        return await asyncio.to_thread(self.send_group_notification, group_id, operation, **kwargs)

    def send_direct_info_notification(
        self,
        user_id: str,
        message: str,
        *,
        extra: str | None = None,
        forged: bool = False,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        """Publish a forged ``RC:InfoNtf`` information notice.

        **Security research only. Do not use this to impersonate staff or send
        misleading system notices.** The tested Blockman DM client renders
        this object for ordinary senders.

        Reported to the vendor as of ``12/02/27 05:47pm EST``. Remove this
        helper once the server/client behavior is patched.
        """

        if not forged:
            raise ValueError(
                "send_direct_info_notification is an explicitly unsafe "
                "research feature; pass forged=True to acknowledge that"
            )
        target = _validate_user(user_id)
        body = str(message)
        if len(body.encode("utf-8")) > 4096:
            raise ValueError("notification message is too long")
        payload = {"message": body}
        if extra is not None:
            payload["extra"] = str(extra)[:4096]
        return self._send_target(
            target,
            "",
            topic="ppMsgP",
            direct=True,
            object_name="RC:InfoNtf",
            content=payload,
            timeout=timeout,
        )

    async def async_send_direct_info_notification(
        self,
        user_id: str,
        message: str,
        **kwargs: Any,
    ) -> DirectMessageResult:
        return await asyncio.to_thread(self.send_direct_info_notification, user_id, message, **kwargs)

    def recall(
        self,
        group_id: str,
        message_uid: str,
        sent_at: int,
        *,
        is_admin: bool = False,
        is_delete: bool = False,
        timeout: float = 10.0,
    ) -> RecallResult:
        """Recall one of this account's own group messages."""

        target = _validate_group(group_id)
        return self._recall_target(
            target,
            message_uid,
            sent_at,
            conversation_type=3,
            topic="pgMsgP",
            direct=False,
            is_admin=is_admin,
            is_delete=is_delete,
            timeout=timeout,
        )

    def recall_direct(
        self,
        user_id: str,
        message_uid: str,
        sent_at: int,
        *,
        is_admin: bool = False,
        is_delete: bool = False,
        timeout: float = 10.0,
    ) -> RecallResult:
        """Recall one of this account's own private messages."""

        target = _validate_user(user_id)
        return self._recall_target(
            target,
            message_uid,
            sent_at,
            conversation_type=1,
            topic="ppMsgP",
            direct=True,
            is_admin=is_admin,
            is_delete=is_delete,
            timeout=timeout,
        )

    def _recall_target(
        self,
        target: str,
        message_uid: str,
        sent_at: int,
        *,
        conversation_type: int,
        topic: str,
        direct: bool,
        is_admin: bool,
        is_delete: bool,
        timeout: float,
    ) -> RecallResult:
        uid = str(message_uid).strip()
        if not uid:
            raise ValueError("message_uid must not be empty")
        try:
            timestamp = int(sent_at)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("sent_at must be a Unix timestamp in milliseconds") from exc
        if timestamp <= 0:
            raise ValueError("sent_at must be a Unix timestamp in milliseconds")
        payload = {
            "messageUId": uid,
            "targetId": target,
            "channelId": "",
            "sentTime": timestamp,
            "conversationType": conversation_type,
            "isAdmin": bool(is_admin),
            "isDelete": bool(is_delete),
        }
        result = self._send_target(
            target,
            "",
            topic=topic,
            direct=direct,
            object_name="RC:RcCmd",
            content=payload,
            timeout=timeout,
        )
        return RecallResult(
            target_id=target,
            target_message_uid=uid,
            command_message_uid=result.message_uid,
            timestamp=result.timestamp,
            raw=dict(result.raw),
        )

    def _send_target(
        self,
        target: str,
        message: str,
        *,
        topic: str,
        direct: bool,
        ext_content: Mapping[str, str] | None = None,
        mentions: Iterable[int | str] | None = None,
        mention_all: bool = False,
        mentioned_content: str | None = None,
        object_name: str | None = None,
        content: Mapping[str, Any] | None = None,
        timeout: float = 10.0,
    ) -> GroupMessageResult | DirectMessageResult:
        try:
            import websocket
        except ImportError as exc:
            kind = "private chat" if direct else "group chat"
            raise RongCloudTransportError(
                f"RongCloud {kind} requires websocket-client. Install it "
                "with `pip install bgapi-client[social]`."
            ) from exc

        listener = self._listener
        if listener is not None and listener.is_running:
            if object_name is not None:
                return listener.send_object(
                    target,
                    object_name,
                    dict(content or {}),
                    topic=topic,
                    direct=direct,
                    timeout=timeout,
                )
            if direct:
                return listener.send_direct_text(
                    target,
                    message,
                    ext_content=ext_content,
                    timeout=timeout,
                )
            kwargs = {}
            if mentions is not None:
                kwargs["mentions"] = mentions
            if mention_all:
                kwargs["mention_all"] = True
            if mentioned_content is not None:
                kwargs["mentioned_content"] = mentioned_content
            return listener.send_text(
                target,
                message,
                ext_content=ext_content,
                timeout=timeout,
                **kwargs,
            )

        token = self._resolve_token()
        device_id = self._resolve_device_id()
        uid = self._resolve_uid()
        server = self._resolve_server(token)
        url = self._websocket_url(server, token, device_id, uid)

        sslopt: dict[str, Any] = {}
        if not self.verify_ssl:
            sslopt = {"cert_reqs": ssl.CERT_NONE, "check_hostname": False}

        ws = None
        try:
            ws = websocket.create_connection(
                url,
                timeout=self.timeout,
                sslopt=sslopt or None,
            )
            ws.settimeout(max(1.0, float(timeout or self.timeout)))
            self._expect_connack(ws)
            message_id = random.randint(1, 65535)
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
            ws.send_binary(frame)
            return self._wait_for_chat_puback(
                ws,
                target,
                message_id,
                timeout,
                topic=topic,
                direct=direct,
            )
        except RongCloudTransportError:
            raise
        except Exception as exc:
            raise RongCloudTransportError(
                f"RongCloud WebSocket send failed: {exc}",
                **({"user_id": target} if direct else {"group_id": target}),
            ) from exc
        finally:
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass

    async def async_send_text(
        self,
        group_id: str,
        text: str,
        *,
        ext_content: Mapping[str, str] | None = None,
        mentions: Iterable[int | str] | None = None,
        mention_all: bool = False,
        mentioned_content: str | None = None,
        timeout: float = 10.0,
    ) -> GroupMessageResult:
        kwargs = {}
        if mentions is not None:
            kwargs["mentions"] = mentions
        if mention_all:
            kwargs["mention_all"] = True
        if mentioned_content is not None:
            kwargs["mentioned_content"] = mentioned_content
        return await asyncio.to_thread(
            self.send_text,
            group_id,
            text,
            ext_content=ext_content,
            timeout=timeout,
            **kwargs,
        )

    async def async_send_direct_text(
        self,
        user_id: str,
        text: str,
        *,
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        return await asyncio.to_thread(
            self.send_direct_text,
            user_id,
            text,
            ext_content=ext_content,
            timeout=timeout,
        )

    async def async_send_image(self, group_id: str, image_url: str, **kwargs: Any) -> GroupMessageResult:
        return await asyncio.to_thread(self.send_image, group_id, image_url, **kwargs)

    async def async_send_direct_image(self, user_id: str, image_url: str, **kwargs: Any) -> DirectMessageResult:
        return await asyncio.to_thread(self.send_direct_image, user_id, image_url, **kwargs)

    async def async_send_voice(self, group_id: str, voice_url: str, **kwargs: Any) -> GroupMessageResult:
        return await asyncio.to_thread(self.send_voice, group_id, voice_url, **kwargs)

    async def async_send_direct_voice(self, user_id: str, voice_url: str, **kwargs: Any) -> DirectMessageResult:
        return await asyncio.to_thread(self.send_direct_voice, user_id, voice_url, **kwargs)

    async def async_recall(self, group_id: str, message_uid: str, sent_at: int, **kwargs: Any) -> RecallResult:
        return await asyncio.to_thread(self.recall, group_id, message_uid, sent_at, **kwargs)

    async def async_recall_direct(self, user_id: str, message_uid: str, sent_at: int, **kwargs: Any) -> RecallResult:
        return await asyncio.to_thread(self.recall_direct, user_id, message_uid, sent_at, **kwargs)

    def listen(
        self,
        callback: Callable[..., Any],
        *,
        group_ids: int | str | Iterable[int | str] | None = None,
        include_self: bool = True,
        backlog: bool = False,
        poll_interval: float = 1.0,
    ) -> Any:
        """Start receiving incoming group messages for this account.

        A listener owns the account's RongCloud session. ``send_text`` on this
        transport uses that same connection while it is running.
        """
        from .rongcloud_listener import GroupMessageSubscription, RongCloudListener

        listener = self._listener
        if listener is not None and listener.is_running:
            return listener.attach_group(
                callback,
                group_ids=group_ids,
                include_self=include_self,
            )
        listener = RongCloudListener(
            self,
            None,
            backlog=backlog,
            timeout=self.timeout,
            poll_interval=poll_interval,
        )
        subscription = listener.add_subscription(
            callback,
            group_ids=group_ids,
            include_self=include_self,
            kind="group",
        )
        self._listener = listener
        listener.start()
        return GroupMessageSubscription(listener, subscription)

    def listen_direct(
        self,
        callback: Callable[..., Any],
        *,
        user_ids: int | str | Iterable[int | str] | None = None,
        include_self: bool = True,
        backlog: bool = False,
        poll_interval: float = 1.0,
    ) -> Any:
        """Start receiving private messages, sharing the group RongCloud socket.

        RongCloud permits one active IM session per token, so direct listeners
        and group listeners must share one ``RongCloudListener``.  Starting a
        direct listener on a transport that already has a group listener
        attaches to that existing session.
        """
        from .rongcloud_listener import DirectMessageSubscription, RongCloudListener

        listener = self._listener
        if listener is not None and listener.is_running:
            return listener.attach_direct(
                callback,
                user_ids=user_ids,
                include_self=include_self,
            )
        listener = RongCloudListener(
            self,
            None,
            backlog=backlog,
            timeout=self.timeout,
            poll_interval=poll_interval,
        )
        subscription = listener.add_subscription(
            callback,
            user_ids=user_ids,
            include_self=include_self,
            kind="direct",
        )
        self._listener = listener
        listener.start()
        return DirectMessageSubscription(listener, subscription)

    def stop_listening(self, timeout: float | None = 5.0) -> None:
        listener = self._listener
        if listener is not None:
            listener.stop(timeout)
        if self._listener is listener:
            self._listener = None

    def _resolve_token(self) -> str:
        if self.token:
            return self.token.strip()
        token = self._account.rongcloud.get_raw_token()
        if not token:
            raise RongCloudTransportError(
                "could not obtain a RongCloud token from the account; "
                "log in first or pass token=..."
            )
        self.token = token
        return token

    def _resolve_device_id(self) -> str:
        if self.device_id:
            return str(self.device_id)
        account_device = getattr(self._account, "device_id", None)
        config = getattr(self._account, "config", None)
        device = account_device or getattr(config, "device_id", None)
        if not device:
            raise RongCloudTransportError(
                "RongCloud requires the app installation's device ID; "
                "log in with BMG_DEVICE_ID/BMG_BMDDH_ID or pass device_id=..."
            )
        self.device_id = str(device)
        return self.device_id

    def _resolve_uid(self) -> str:
        if not self._uid:
            self._uid = str(getattr(self._account, "uid", "") or "")
        if not self._uid:
            raise RongCloudTransportError("account has no user ID; log in first")
        return self._uid

    def _resolve_server(self, token: str) -> str:
        navi_host = _navi_host(token)
        url = (
            f"https://{navi_host}/navi.js?appId={quote(self.app_key, safe='')}"
            f"&token={quote(token, safe='')}&callBack={NAVI_CALLBACK}"
            f"&v={quote(self.sdk_version, safe='')}&r={int(time.time() * 1000)}"
        )
        try:
            response = requests.get(url, timeout=self.timeout, verify=self.verify_ssl)
            response.raise_for_status()
            payload = _parse_navi(response.text)
        except Exception as exc:
            raise RongCloudTransportError(
                f"RongCloud navi request failed: {exc}"
            ) from exc
        if payload.get("code") not in (200, "200"):
            raise RongCloudTransportError(
                f"RongCloud navi rejected the token: {payload.get('code')}"
            )
        server = payload.get("server")
        if not server:
            raise RongCloudTransportError("RongCloud navi returned no server")
        return str(server)

    def _websocket_url(self, server: str, token: str, device_id: str, uid: str) -> str:
        host = server.strip()
        if host.startswith("ws://") or host.startswith("wss://"):
            base = host.rstrip("/")
        else:
            base = f"wss://{host}"
        params = {
            "appId": self.app_key,
            "token": token,
            "sdkVer": self.sdk_version,
            "apiVer": str(random.randint(0, 999999)),
            "deviceId": device_id,
            "clientId": uid,
            "platform": "android",
        }
        query = "&".join(f"{key}={quote(str(value), safe='')}" for key, value in params.items())
        return f"{base}/websocket?{query}"

    def _expect_connack(self, ws: Any) -> None:
        try:
            raw = ws.recv()
        except Exception as exc:
            raise RongCloudTransportError(f"RongCloud connect failed: {exc}") from exc
        data = _as_bytes(raw)
        if not data:
            raise RongCloudTransportError("RongCloud closed the connection before ConnAck")
        if _message_type(data) != 2:
            raise RongCloudTransportError(
                f"expected RongCloud ConnAck, got type {_message_type(data)}"
            )
        if len(data) < 3:
            raise RongCloudTransportError("malformed RongCloud ConnAck")
        status = data[2]
        if status != 0:
            raise RongCloudTransportError(
                f"RongCloud rejected the session (status {status})",
                code=str(status),
            )

    def _wait_for_puback(
        self,
        ws: Any,
        group_id: str,
        message_id: int,
        timeout: float,
    ) -> GroupMessageResult:
        return self._wait_for_chat_puback(
            ws,
            group_id,
            message_id,
            timeout,
            topic="pgMsgP",
            direct=False,
        )

    def _wait_for_chat_puback(
        self,
        ws: Any,
        target: str,
        message_id: int,
        timeout: float,
        *,
        topic: str,
        direct: bool,
    ) -> GroupMessageResult | DirectMessageResult:
        deadline = time.monotonic() + max(1.0, float(timeout or self.timeout))
        label = "private message" if direct else "group message"
        while time.monotonic() < deadline:
            try:
                raw = ws.recv()
            except Exception as exc:
                raise RongCloudTransportError(
                    f"RongCloud closed the connection before PubAck: {exc}",
                    **({"user_id": target} if direct else {"group_id": target}),
                    code="CONNECTION_CLOSED",
                ) from exc
            data = _as_bytes(raw)
            if not data:
                continue
            kind = _message_type(data)
            if kind == 4:
                ack_id, status, timestamp, message_uid = _parse_puback(data)
                if ack_id != message_id:
                    continue
                if status not in (0, None):
                    raise RongCloudTransportError(
                        f"RongCloud rejected the {label} (status {status})",
                        **({"user_id": target} if direct else {"group_id": target}),
                        code=str(status),
                    )
                raw_result = {
                    "transport": "rongcloud",
                    "topic": topic,
                    "message_id": message_id,
                    "status": status,
                }
                if direct:
                    return DirectMessageResult(
                        user_id=target,
                        message_uid=message_uid,
                        timestamp=timestamp,
                        raw=raw_result,
                    )
                return GroupMessageResult(
                    group_id=target,
                    message_uid=message_uid,
                    timestamp=timestamp,
                    raw=raw_result,
                )
            if kind == 14:
                raise RongCloudTransportError(
                    "RongCloud disconnected the session",
                    **({"user_id": target} if direct else {"group_id": target}),
                    code="DISCONNECTED",
                )
            # Ignore unrelated server traffic (for example PingResp).
        raise RongCloudTransportError(
            f"timed out waiting for RongCloud PubAck ({label})",
            **({"user_id": target} if direct else {"group_id": target}),
            code="TIMEOUT",
        )


def _normalize_mentions(mentions: Iterable[int | str] | None) -> tuple[str, ...]:
    if mentions is None:
        return ()
    if isinstance(mentions, (str, int)):
        mentions = (mentions,)
    targets: list[str] = []
    seen: set[str] = set()
    for value in mentions:
        target = str(value).strip()
        if not target.isdigit() or int(target) <= 0:
            raise ValueError("mention user IDs must be positive numeric IDs")
        if target not in seen:
            seen.add(target)
            targets.append(target)
    return tuple(targets)


def _validate_group(group_id: str | int) -> str:
    target = str(group_id).strip()
    if not target.isdigit() or int(target) <= 0:
        raise ValueError("group_id must be a positive numeric group ID")
    return target


def _validate_user(user_id: str | int) -> str:
    target = str(user_id).strip()
    if not target.isdigit() or int(target) <= 0:
        raise ValueError("user_id must be a positive numeric user ID")
    return target


def _validate_text(text: str) -> str:
    message = str(text)
    if not message.strip():
        raise ValueError("text must not be empty")
    if len(message.encode("utf-8")) > 10_240:
        raise ValueError("text exceeds Blockman/RongCloud's 10 KiB limit")
    return message


def _navi_host(token: str) -> str:
    if "@" in token:
        hosts = token.split("@", 1)[1]
        host = hosts.split(";", 1)[0].strip()
        if host:
            return host
    return "nav.cn.ronghub.com"


def _parse_navi(text: str) -> dict[str, Any]:
    body = text.strip()
    marker = NAVI_CALLBACK + "("
    start = body.find(marker)
    end = body.rfind(")")
    if start >= 0 and end > start:
        body = body[start + len(marker):end]
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("navi response is not an object")
    return data


def _message_type(data: bytes) -> int:
    return (data[0] >> 4) & 15


def _as_bytes(raw: Any) -> bytes:
    if isinstance(raw, bytes):
        return raw
    if isinstance(raw, bytearray):
        return bytes(raw)
    if isinstance(raw, str):
        return raw.encode("latin-1", "ignore")
    return bytes(raw)


def _utf(value: str) -> bytes:
    encoded = value.encode("utf-8")
    if len(encoded) > 65535:
        raise ValueError("RongCloud UTF field is too long")
    return struct.pack(">H", len(encoded)) + encoded


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _field(number: int, wire_type: int, payload: bytes) -> bytes:
    return _varint((number << 3) | wire_type) + payload


def _field_string(number: int, value: str) -> bytes:
    encoded = value.encode("utf-8")
    return _field(number, 2, _varint(len(encoded)) + encoded)


def _field_int(number: int, value: int) -> bytes:
    return _field(number, 0, _varint(value))


def _publish_frame(
    group_id: str,
    text: str,
    message_id: int,
    ext_content: Mapping[str, str] | None = None,
    *,
    mentions: Iterable[int | str] | None = None,
    mention_all: bool = False,
    mentioned_content: str | None = None,
) -> bytes:
    return _publish_chat_frame(
        "pgMsgP",
        group_id,
        text,
        message_id,
        ext_content,
        mentions=mentions,
        mention_all=mention_all,
        mentioned_content=mentioned_content,
    )


def _direct_publish_frame(
    user_id: str,
    text: str,
    message_id: int,
    ext_content: Mapping[str, str] | None = None,
) -> bytes:
    return _publish_chat_frame(
        "ppMsgP",
        user_id,
        text,
        message_id,
        ext_content,
    )


def _publish_chat_frame(
    topic: str,
    target: str,
    text: str,
    message_id: int,
    ext_content: Mapping[str, str] | None = None,
    *,
    mentions: Iterable[int | str] | None = None,
    mention_all: bool = False,
    mentioned_content: str | None = None,
) -> bytes:
    content: dict[str, Any] = {"content": text}
    if ext_content:
        content["extra"] = json.dumps(dict(ext_content), separators=(",", ":"), ensure_ascii=False)
    mention_ids = _normalize_mentions(mentions)
    if mention_all and mention_ids:
        raise ValueError("use mention_all or mentions, not both")
    if mention_all:
        info: dict[str, Any] = {"type": 1}
        if mentioned_content is not None:
            info["mentionedContent"] = str(mentioned_content)
        content["mentionedInfo"] = info
    elif mention_ids:
        info = {"type": 2, "userIdList": list(mention_ids)}
        if mentioned_content is not None:
            info["mentionedContent"] = str(mentioned_content)
        content["mentionedInfo"] = info
    return _publish_object_frame(
        topic,
        target,
        "RC:TxtMsg",
        content,
        message_id,
    )


def _publish_object_frame(
    topic: str,
    target: str,
    object_name: str,
    content: Mapping[str, Any],
    message_id: int,
) -> bytes:
    """Build a PUBLISH frame for any RongCloud message object.

    The content is JSON-serialised once; callers must pass plain data, never
    pre-serialised code or executable objects.
    """

    name = str(object_name).strip()
    if not name:
        raise ValueError("object_name must not be empty")
    encoded_content = json.dumps(
        dict(content),
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    upstream = (
        _field_int(1, 3)
        + _field_string(2, name)
        + _field(3, 2, _varint(len(encoded_content)) + encoded_content)
    )
    return (
        bytes([0x32])                         # PUBLISH, QoS 1
        + _utf(topic)
        + _utf(str(target))
        + struct.pack(">H", message_id)
        + upstream
    )


def _parse_puback(data: bytes) -> tuple[int | None, int | None, int | None, str | None]:
    payload = data[1:]
    if len(payload) < 2:
        return None, None, None, None
    message_id = int.from_bytes(payload[:2], "big")
    if len(payload) < 10:
        return message_id, None, None, None
    date = int.from_bytes(payload[2:6], "big")
    status = int.from_bytes(payload[6:8], "big")
    millisecond = int.from_bytes(payload[8:10], "big")
    message_uid = None
    if len(payload) >= 12:
        length = int.from_bytes(payload[10:12], "big")
        if len(payload) >= 12 + length:
            message_uid = payload[12:12 + length].decode("utf-8", "replace")
    return message_id, status, date * 1000 + millisecond, message_uid
