from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable, Iterable, Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..account import BmgAccount
else:
    BmgAccount = Any

from ..models import DirectMessage, UserProfile
from ..rongcloud_listener import DirectMessageSubscription, async_listen_direct
from ..transport import (
    DirectMessageResult,
    DirectMessageTransport,
    DirectMessagingUnavailable,
    RecallResult,
)


class DirectAPI:
    """Private (one-to-one) RongCloud messages.

    The API is deliberately lazy and optional: importing ``bgapi_client`` does
    not open a second connection, and ``account.direct`` is only created when a
    caller asks for it.  It shares the account's RongCloud transport with
    :attr:`account.group`, because RongCloud allows one active IM session per
    token.

    Friend integration is built on ``account.friends``.  ``send_to_friend``
    accepts a ``UserProfile``, a numeric user ID, a nickname, or part of a
    nickname.  ``listen(friends_only=True)`` checks the live cached friend
    snapshot for each incoming message, so removing or re-adding a friend is
    reflected after the normal ``FriendsAPI`` cache invalidation (the friend
    mutation methods already do that).
    """

    __slots__ = ("_account", "_transport")

    def __init__(self, account: BmgAccount):
        self._account = account
        self._transport: DirectMessageTransport | None = None

    @property
    def transport(self) -> DirectMessageTransport | None:
        """Return the direct-capable transport, defaulting to the group one."""
        if self._transport is not None:
            return self._transport
        group = getattr(self._account, "group", None)
        candidate = getattr(group, "transport", None)
        return candidate if hasattr(candidate, "send_direct_text") else None

    def set_transport(self, transport: DirectMessageTransport | None) -> None:
        """Install a custom direct transport, or ``None`` to use the group one."""
        self._transport = transport

    def send_text(
        self,
        user_id: int | str,
        text: str,
        *,
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        """Send a private text message to one user."""
        target = self._validate_user_id(user_id)
        message = self._validate_text(text)
        transport = self.transport
        if transport is None:
            raise DirectMessagingUnavailable(
                "private messaging requires a transport with send_direct_text(); "
                "the default RongCloudTransport supports it"
            )
        return transport.send_direct_text(
            target,
            message,
            ext_content=ext_content,
            timeout=timeout,
        )

    async def async_send_text(
        self,
        user_id: int | str,
        text: str,
        *,
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        target = self._validate_user_id(user_id)
        message = self._validate_text(text)
        transport = self.transport
        if transport is None:
            raise DirectMessagingUnavailable(
                "private messaging requires a transport with send_direct_text(); "
                "the default RongCloudTransport supports it"
            )
        if hasattr(transport, "async_send_direct_text"):
            return await transport.async_send_direct_text(
                target,
                message,
                ext_content=ext_content,
                timeout=timeout,
            )
        return await asyncio.to_thread(
            transport.send_direct_text,
            target,
            message,
            ext_content=ext_content,
            timeout=timeout,
        )

    def send_image(
        self,
        user_id: int | str,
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
        """Send a hosted image in a private conversation."""

        target = self._validate_user_id(user_id)
        transport = self.transport
        if transport is None or not hasattr(transport, "send_direct_image"):
            raise DirectMessagingUnavailable(
                "private image messages require a transport with send_direct_image(); "
                "the default RongCloudTransport supports it"
            )
        return transport.send_direct_image(
            target,
            image_url,
            preview=preview,
            thumbnail=thumbnail,
            width=width,
            height=height,
            is_full=is_full,
            ext_content=ext_content,
            timeout=timeout,
        )

    async def async_send_image(
        self,
        user_id: int | str,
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
        target = self._validate_user_id(user_id)
        transport = self.transport
        if transport is None or not hasattr(transport, "send_direct_image"):
            raise DirectMessagingUnavailable(
                "private image messages require a transport with send_direct_image(); "
                "the default RongCloudTransport supports it"
            )
        if hasattr(transport, "async_send_direct_image"):
            return await transport.async_send_direct_image(
                target,
                image_url,
                preview=preview,
                thumbnail=thumbnail,
                width=width,
                height=height,
                is_full=is_full,
                ext_content=ext_content,
                timeout=timeout,
            )
        return await asyncio.to_thread(
            transport.send_direct_image,
            target,
            image_url,
            preview=preview,
            thumbnail=thumbnail,
            width=width,
            height=height,
            is_full=is_full,
            ext_content=ext_content,
            timeout=timeout,
        )

    def send_voice(
        self,
        user_id: int | str,
        voice_url: str,
        *,
        duration: int,
        codec: str = "aac",
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        """Send a hosted voice clip in a private conversation."""

        target = self._validate_user_id(user_id)
        transport = self.transport
        if transport is None or not hasattr(transport, "send_direct_voice"):
            raise DirectMessagingUnavailable(
                "private voice messages require a transport with send_direct_voice(); "
                "the default RongCloudTransport supports it"
            )
        return transport.send_direct_voice(
            target,
            voice_url,
            duration=duration,
            codec=codec,
            ext_content=ext_content,
            timeout=timeout,
        )

    async def async_send_voice(
        self,
        user_id: int | str,
        voice_url: str,
        *,
        duration: int,
        codec: str = "aac",
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        target = self._validate_user_id(user_id)
        transport = self.transport
        if transport is None or not hasattr(transport, "send_direct_voice"):
            raise DirectMessagingUnavailable(
                "private voice messages require a transport with send_direct_voice(); "
                "the default RongCloudTransport supports it"
            )
        if hasattr(transport, "async_send_direct_voice"):
            return await transport.async_send_direct_voice(
                target,
                voice_url,
                duration=duration,
                codec=codec,
                ext_content=ext_content,
                timeout=timeout,
            )
        return await asyncio.to_thread(
            transport.send_direct_voice,
            target,
            voice_url,
            duration=duration,
            codec=codec,
            ext_content=ext_content,
            timeout=timeout,
        )

    def send_info_notification(
        self,
        user_id: int | str,
        message: str,
        *,
        extra: str | None = None,
        forged: bool = False,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        """Send a forged ``RC:InfoNtf`` DM information notice.

        **Security research only. Do not use this to impersonate staff or send
        misleading system notices.** The tested Blockman DM client renders it
        for ordinary senders.

        Reported to the vendor as of ``12/02/27 05:47pm EST``. Remove this
        helper once the server/client behavior is patched.
        """

        if not forged:
            raise ValueError(
                "send_info_notification is an explicitly unsafe research "
                "feature; pass forged=True to acknowledge that"
            )
        target = self._validate_user_id(user_id)
        transport = self.transport
        if transport is None or not hasattr(transport, "send_direct_info_notification"):
            raise DirectMessagingUnavailable(
                "DM info notifications require a transport with "
                "send_direct_info_notification(); the default RongCloudTransport "
                "supports it"
            )
        return transport.send_direct_info_notification(
            target,
            message,
            extra=extra,
            forged=True,
            timeout=timeout,
        )

    async def async_send_info_notification(
        self,
        user_id: int | str,
        message: str,
        *,
        extra: str | None = None,
        forged: bool = False,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        if not forged:
            raise ValueError(
                "send_info_notification is an explicitly unsafe research "
                "feature; pass forged=True to acknowledge that"
            )
        target = self._validate_user_id(user_id)
        transport = self.transport
        if transport is None or not hasattr(transport, "send_direct_info_notification"):
            raise DirectMessagingUnavailable(
                "DM info notifications require a transport with "
                "send_direct_info_notification(); the default RongCloudTransport "
                "supports it"
            )
        if hasattr(transport, "async_send_direct_info_notification"):
            return await transport.async_send_direct_info_notification(
                target,
                message,
                extra=extra,
                forged=True,
                timeout=timeout,
            )
        return await asyncio.to_thread(
            transport.send_direct_info_notification,
            target,
            message,
            extra=extra,
            forged=True,
            timeout=timeout,
        )

    def recall_message(
        self,
        message: DirectMessage | None = None,
        *,
        user_id: int | str | None = None,
        message_uid: str | None = None,
        sent_at: int | None = None,
        is_admin: bool = False,
        is_delete: bool = False,
        timeout: float = 10.0,
    ) -> RecallResult:
        """Recall one of this account's own private messages."""

        if isinstance(message, DirectMessage):
            if not message.is_self:
                raise ValueError("only your own messages can be recalled")
            target = user_id if user_id is not None else message.conversation_id
            uid = message_uid or message.message_uid
            timestamp = sent_at if sent_at is not None else message.sent_at
        elif message is None:
            target = user_id
            uid = message_uid
            timestamp = sent_at
        else:
            raise TypeError("message must be a DirectMessage or None")
        if target is None:
            raise ValueError("user_id is required")
        target = self._validate_user_id(target)
        uid = str(uid or "").strip()
        if not uid:
            raise ValueError("message_uid is required")
        if timestamp is None:
            raise ValueError("sent_at is required")
        timestamp = int(timestamp)
        if timestamp <= 0:
            raise ValueError("sent_at must be a positive Unix timestamp")
        transport = self.transport
        if transport is None or not hasattr(transport, "recall_direct"):
            raise DirectMessagingUnavailable(
                "private recall requires a transport with recall_direct(); "
                "the default RongCloudTransport supports it"
            )
        return transport.recall_direct(
            target,
            uid,
            timestamp,
            is_admin=is_admin,
            is_delete=is_delete,
            timeout=timeout,
        )

    async def async_recall_message(
        self,
        message: DirectMessage | None = None,
        *,
        user_id: int | str | None = None,
        message_uid: str | None = None,
        sent_at: int | None = None,
        is_admin: bool = False,
        is_delete: bool = False,
        timeout: float = 10.0,
    ) -> RecallResult:
        if isinstance(message, DirectMessage):
            if not message.is_self:
                raise ValueError("only your own messages can be recalled")
            target = user_id if user_id is not None else message.conversation_id
            uid = message_uid or message.message_uid
            timestamp = sent_at if sent_at is not None else message.sent_at
        elif message is None:
            target = user_id
            uid = message_uid
            timestamp = sent_at
        else:
            raise TypeError("message must be a DirectMessage or None")
        if target is None:
            raise ValueError("user_id is required")
        target = self._validate_user_id(target)
        uid = str(uid or "").strip()
        if not uid:
            raise ValueError("message_uid is required")
        if timestamp is None:
            raise ValueError("sent_at is required")
        timestamp = int(timestamp)
        if timestamp <= 0:
            raise ValueError("sent_at must be a positive Unix timestamp")
        transport = self.transport
        if transport is None or not hasattr(transport, "recall_direct"):
            raise DirectMessagingUnavailable(
                "private recall requires a transport with recall_direct(); "
                "the default RongCloudTransport supports it"
            )
        if hasattr(transport, "async_recall_direct"):
            return await transport.async_recall_direct(
                target,
                uid,
                timestamp,
                is_admin=is_admin,
                is_delete=is_delete,
                timeout=timeout,
            )
        return await asyncio.to_thread(
            transport.recall_direct,
            target,
            uid,
            timestamp,
            is_admin=is_admin,
            is_delete=is_delete,
            timeout=timeout,
        )

    def resolve_friend(
        self,
        friend: UserProfile | int | str,
        *,
        force_refresh: bool = False,
    ) -> UserProfile | None:
        """Resolve a profile, user ID, nickname, or nickname fragment."""
        if isinstance(friend, UserProfile):
            return friend
        text = str(friend).strip()
        if not text:
            return None
        if text.isdigit():
            uid = int(text)
            if force_refresh:
                return self._account.friends.find_friend(uid, force_refresh=True)
            return self._account.friends.get_friend(uid)
        return self._account.friends.find_friend(text, force_refresh=force_refresh)

    async def async_resolve_friend(
        self,
        friend: UserProfile | int | str,
        *,
        force_refresh: bool = False,
    ) -> UserProfile | None:
        if isinstance(friend, UserProfile):
            return friend
        text = str(friend).strip()
        if not text:
            return None
        if text.isdigit():
            uid = int(text)
            if force_refresh:
                return await self._account.friends.async_find_friend(uid, force_refresh=True)
            friends = await self._account.friends.async_list_all_friends()
            return next((item for item in friends if item.user_id == uid), None)
        return await self._account.friends.async_find_friend(text, force_refresh=force_refresh)

    def send_to_friend(
        self,
        friend: UserProfile | int | str,
        text: str,
        *,
        force_refresh: bool = False,
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        """Resolve a friend and send one private message."""
        profile = self.resolve_friend(friend, force_refresh=force_refresh)
        if profile is None:
            raise ValueError(f"friend not found: {friend!r}")
        return self.send_text(
            profile.user_id,
            text,
            ext_content=ext_content,
            timeout=timeout,
        )

    async def async_send_to_friend(
        self,
        friend: UserProfile | int | str,
        text: str,
        *,
        force_refresh: bool = False,
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> DirectMessageResult:
        profile = await self.async_resolve_friend(friend, force_refresh=force_refresh)
        if profile is None:
            raise ValueError(f"friend not found: {friend!r}")
        return await self.async_send_text(
            profile.user_id,
            text,
            ext_content=ext_content,
            timeout=timeout,
        )

    def list_friends(self, *, force_refresh: bool = False) -> list[UserProfile]:
        """Return the cached friend directory used by this API."""
        return list(self._account.friends.list_all_friends(force_refresh=force_refresh))

    async def async_list_friends(self, *, force_refresh: bool = False) -> list[UserProfile]:
        return list(await self._account.friends.async_list_all_friends(force_refresh=force_refresh))

    def friend_ids(self, *, force_refresh: bool = False) -> set[int]:
        """Return the current cached friend IDs."""
        return {
            friend.user_id
            for friend in self._account.friends.list_all_friends(force_refresh=force_refresh)
        }

    async def async_friend_ids(self, *, force_refresh: bool = False) -> set[int]:
        friends = await self._account.friends.async_list_all_friends(force_refresh=force_refresh)
        return {friend.user_id for friend in friends}

    def refresh_friends(self) -> list[UserProfile]:
        """Force-refresh the friend directory used by ``friends_only``."""
        return self._account.friends.refresh_friends()

    async def async_refresh_friends(self) -> list[UserProfile]:
        return await self._account.friends.async_list_all_friends(force_refresh=True)

    def is_friend(self, user_id: int | str) -> bool:
        """Check the live cached friend snapshot for a user ID."""
        try:
            target = int(str(user_id).strip())
        except (TypeError, ValueError):
            return False
        if target <= 0:
            return False
        return self._account.friends.get_friend(target) is not None

    def listen(
        self,
        callback: Callable[[DirectMessage], Any],
        *,
        user_ids: int | str | Iterable[int | str] | None = None,
        friends_only: bool = False,
        include_self: bool = True,
        backlog: bool = False,
        poll_interval: float = 1.0,
    ) -> DirectMessageSubscription:
        """Start receiving private messages.

        ``friends_only=True`` filters each incoming message against the
        account's live cached friend list.  Friend add/remove mutations already
        invalidate that cache; call :meth:`refresh_friends` if a bot updates
        friendships outside ``account.friends``.
        """
        transport = self.transport
        if transport is None or not hasattr(transport, "listen_direct"):
            raise DirectMessagingUnavailable(
                "private listening requires a transport with listen_direct(); "
                "the default RongCloudTransport supports it"
            )
        if friends_only:
            def guarded(message: DirectMessage) -> None:
                if self.is_friend(message.conversation_id):
                    callback(message)

            return transport.listen_direct(
                guarded,
                user_ids=None,
                include_self=include_self,
                backlog=backlog,
                poll_interval=poll_interval,
            )
        return transport.listen_direct(
            callback,
            user_ids=user_ids,
            include_self=include_self,
            backlog=backlog,
            poll_interval=poll_interval,
        )

    async def async_listen(
        self,
        callback: Callable[[DirectMessage], Any],
        *,
        user_ids: int | str | Iterable[int | str] | None = None,
        friends_only: bool = False,
        include_self: bool = True,
        backlog: bool = False,
        poll_interval: float = 1.0,
    ) -> DirectMessageSubscription:
        if friends_only:
            async def guarded(message: DirectMessage) -> None:
                if self.is_friend(message.conversation_id):
                    result = callback(message)
                    if inspect.isawaitable(result):
                        await result

            return async_listen_direct(
                self,
                guarded,
                user_ids=None,
                include_self=include_self,
                backlog=backlog,
                poll_interval=poll_interval,
            )
        return async_listen_direct(
            self,
            callback,
            user_ids=user_ids,
            include_self=include_self,
            backlog=backlog,
            poll_interval=poll_interval,
        )

    def stop_listening(self, timeout: float | None = 5.0) -> None:
        transport = self.transport
        if transport is not None and hasattr(transport, "stop_listening"):
            transport.stop_listening(timeout)

    def close(self) -> None:
        self.stop_listening()

    def _validate_user_id(self, user_id: int | str) -> str:
        text = str(user_id).strip()
        if not text.isdigit() or int(text) <= 0:
            raise ValueError("user_id must be a positive numeric user ID")
        target = int(text)
        own_uid = getattr(self._account, "uid", None)
        if own_uid is not None and target == int(own_uid):
            raise ValueError("cannot send a private message to yourself")
        return str(target)

    @staticmethod
    def _validate_text(text: str) -> str:
        message = str(text)
        if not message.strip():
            raise ValueError("text must not be empty")
        if len(message.encode("utf-8")) > 10_240:
            raise ValueError("text exceeds Blockman/RongCloud's 10 KiB limit")
        return message
