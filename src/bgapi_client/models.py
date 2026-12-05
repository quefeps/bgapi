from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import IntEnum
from typing import Any

from .media import (
    IMAGE_OBJECT_NAMES,
    VOICE_OBJECT_NAMES,
    ImageMedia,
    VoiceMedia,
    image_media_from_content,
    voice_media_from_content,
)


@dataclass(slots=True)
class UserProfile:
    user_id: int
    nick_name: str
    pic_url: str | None = None
    level: int = 0
    vip_level: int = 0
    gender: int = 0
    birthday: str | None = None
    details: str | None = None
    clan_id: int | None = None
    clan_name: str | None = None
    clan_role: int | None = None
    friend_num: int | None = None
    family_num: int | None = None
    decoration_count: int | None = None
    suit_count: int | None = None
    atlas_count: int | None = None
    atlas_total: int | None = None
    career: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> UserProfile | None:
        if not data:
            return None
        return cls(
            user_id=int(data.get("userId", 0)),
            nick_name=data.get("nickName", ""),
            pic_url=data.get("picUrl"),
            level=int(data.get("level") or data.get("userLevel") or 0),
            vip_level=int(data.get("vipLevel") or data.get("vipLv") or 0),
            gender=int(data.get("gender") or data.get("sex") or 0),
            birthday=data.get("birthday"),
            details=data.get("details"),
            clan_id=int(data["clanId"]) if data.get("clanId") not in (None, "", 0, "0") else None,
            clan_name=data.get("clanName"),
            clan_role=int(data["clanRole"]) if data.get("clanRole") not in (None, "", 0, "0") else None,
            friend_num=data.get("friendNum"),
            family_num=data.get("familyNum"),
            decoration_count=data.get("decorationCount"),
            suit_count=data.get("suitCount"),
            atlas_count=data.get("ownedAtlasCount"),
            atlas_total=data.get("totalAtlasCount"),
        )


@dataclass(frozen=True, slots=True)
class AccountFriendMatch:
    """A friend profile returned by a specific logged-in account."""

    username: str
    account_uid: int | None
    friend: UserProfile


@dataclass(slots=True)
class UserStats:
    user_id: int
    career: dict[str, Any] = field(default_factory=dict)
    friend_num: int | None = None
    family_num: int | None = None
    decoration_count: int | None = None
    suit_count: int | None = None
    atlas_count: int | None = None
    atlas_total: int | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> UserStats | None:
        if not data:
            return None
        game = data.get("game") or {}
        friend = data.get("friend") or {}
        decoration = data.get("decoration") or {}
        return cls(
            user_id=int(data.get("userId", 0)),
            career=game,
            friend_num=friend.get("friendNum"),
            family_num=friend.get("familyNum"),
            decoration_count=decoration.get("decorationCount"),
            suit_count=decoration.get("suitCount"),
            atlas_count=decoration.get("ownedAtlasCount"),
            atlas_total=decoration.get("totalAtlasCount"),
        )


@dataclass(frozen=True, slots=True)
class AccountRegistration:
    """When a Blockman GO account was created.

    ``register_time_ms`` is the raw server value (Unix milliseconds UTC).
    ``registered_at`` is the same instant as a timezone-aware ``datetime`` so
    callers do not have to divide by 1000 or guess the timezone.
    """

    user_id: int
    register_time_ms: int
    registered_at: datetime
    nick_name: str | None = None
    region: str | None = None
    language: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> AccountRegistration | None:
        if not isinstance(data, dict) or not data:
            return None
        raw = data.get("registerTime")
        if raw in (None, ""):
            return None
        try:
            register_time_ms = int(raw)
        except (TypeError, ValueError, OverflowError):
            return None
        if register_time_ms <= 0:
            return None
        # The live API returns milliseconds (13 digits). Accept seconds too so
        # older captures and hand-written fixtures keep working.
        if register_time_ms < 10_000_000_000:
            register_time_ms *= 1000
        try:
            registered_at = datetime.fromtimestamp(register_time_ms / 1000, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
        try:
            user_id = int(data.get("userId") or data.get("id") or 0)
        except (TypeError, ValueError, OverflowError):
            user_id = 0
        return cls(
            user_id=user_id,
            register_time_ms=register_time_ms,
            registered_at=registered_at,
            nick_name=data.get("name") or data.get("nickName"),
            region=data.get("region"),
            language=data.get("language"),
        )


@dataclass(slots=True)
class ClanRole:
    clan_id: int
    clan_name: str
    role: int

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ClanRole | None:
        if not data:
            return None
        cid = data.get("clanId")
        if cid in (None, "", 0, "0"):
            return None
        return cls(
            clan_id=int(cid),
            clan_name=data.get("clanName", ""),
            role=int(data.get("role", 0)),
        )


@dataclass(slots=True)
class ClanInfo:
    clan_id: int
    name: str
    level: int
    member_count: int
    max_members: int
    chief_id: int
    chief_name: str
    details: str | None = None
    head_pic: str | None = None
    tags: list[str] = field(default_factory=list)
    currency: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ClanInfo | None:
        if not data:
            return None
        return cls(
            clan_id=int(data.get("clanId", 0)),
            name=data.get("name", ""),
            level=int(data.get("level", 0)),
            member_count=int(data.get("memberCount", 0)),
            max_members=int(data.get("maxMembers", 0)),
            chief_id=int(data.get("chiefId", 0)),
            chief_name=data.get("chiefName", ""),
            details=data.get("details"),
            head_pic=data.get("headPic"),
            tags=data.get("tags") or [],
            currency=int(data.get("currency", 0)),
        )


@dataclass(slots=True)
class ClanMember:
    user_id: int
    nick_name: str
    role: int
    level: int
    contribution: int
    last_online: int
    pic_url: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ClanMember | None:
        if not data:
            return None
        return cls(
            user_id=int(data.get("userId", 0)),
            nick_name=data.get("nickName", ""),
            role=int(data.get("role", 0)),
            level=int(data.get("level", 0)),
            contribution=int(data.get("contribution", 0)),
            last_online=int(data.get("lastOnline", 0)),
            pic_url=data.get("picUrl"),
        )


@dataclass(slots=True)
class DecorationItem:
    id: int
    name: str
    category: int
    icon: str | None = None
    is_suit: bool = False
    price: int = 0
    owned: bool = False
    using: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> DecorationItem | None:
        if not data:
            return None
        return cls(
            id=int(data.get("id", 0)),
            name=data.get("name", ""),
            category=int(data.get("category", 0)),
            icon=data.get("icon"),
            is_suit=bool(data.get("isSuit", False)),
            price=int(data.get("price", 0)),
            owned=bool(data.get("owned", False)),
            using=bool(data.get("using", False)),
        )


@dataclass(slots=True)
class Wardrobe:
    items: list[DecorationItem] = field(default_factory=list)

    @classmethod
    def from_list(cls, data: list[dict[str, Any]] | None) -> Wardrobe:
        if not data:
            return cls()
        items = [DecorationItem.from_dict(d) for d in data if d]
        return cls(items=[item for item in items if item is not None])


@dataclass(slots=True)
class GroupInfo:
    group_id: int
    group_name: str
    owner_id: int
    member_count: int
    max_members: int
    invite_status: int
    notice: str | None = None
    notice_pic: str | None = None
    members: list['GroupMember'] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> GroupInfo | None:
        if not data:
            return None
        from .models import GroupMember
        members_data = (
            data.get("members")
            or data.get("memberList")
            or data.get("groupMembers")
            or []
        )
        members = [m for m in (GroupMember.from_dict(item) for item in members_data if item) if m]
        return cls(
            group_id=int(data.get("groupId", 0)),
            group_name=data.get("groupName", ""),
            owner_id=int(data.get("ownerId", 0)),
            member_count=int(data.get("memberCount") or len(members)),
            max_members=int(data.get("maxMembers", 0)),
            invite_status=int(data.get("inviteStatus", 0)),
            notice=data.get("groupNotice"),
            notice_pic=data.get("noticePic"),
            members=members,
        )

    def member(self, user_id: int) -> GroupMember | None:
        """Return a member from the embedded member list, if present."""
        target = int(user_id)
        return next((member for member in self.members if member.user_id == target), None)

    def is_owner(self, user_id: int) -> bool:
        return int(user_id) == self.owner_id


@dataclass(slots=True)
class GroupMessage:
    """One incoming RongCloud group message.

    ``text`` is populated for ``RC:TxtMsg``. Other object names keep their
    decoded JSON in ``content`` and remain available through ``object_name``
    and ``raw``.
    """

    group_id: str
    sender_id: str
    object_name: str
    text: str | None = None
    content: dict[str, Any] | None = None
    message_uid: str | None = None
    sent_at: int | None = None
    is_self: bool = False
    mentioned_user_ids: tuple[str, ...] = ()
    mention_all: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    def mentions(self, user_id: int | str) -> bool:
        """Return whether this message mentions ``user_id`` or everyone."""
        return self.mention_all or str(user_id) in self.mentioned_user_ids

    @property
    def image(self) -> ImageMedia | None:
        """Parsed image metadata for ``RC:ImgMsg``, without fetching it."""
        if self.object_name not in IMAGE_OBJECT_NAMES:
            return None
        return image_media_from_content(self.content)

    @property
    def voice(self) -> VoiceMedia | None:
        """Parsed voice metadata for ``RC:HQVCMsg``/``RC:VcMsg``."""
        if self.object_name not in VOICE_OBJECT_NAMES:
            return None
        return voice_media_from_content(self.content)

    @property
    def media(self) -> ImageMedia | VoiceMedia | None:
        """Return parsed image or voice metadata, if this is a media message."""
        return self.image or self.voice

    @property
    def image_url(self) -> str | None:
        """Safe convenience URL for image content, when present."""
        image = self.image
        return image.url if image else None

    @property
    def voice_url(self) -> str | None:
        """Safe convenience URL for voice content, when present."""
        voice = self.voice
        return voice.url if voice else None


@dataclass(slots=True)
class DirectMessage:
    """One incoming RongCloud private message.

    ``conversation_id`` is the other user's ID.  RongCloud calls this the
    private conversation target: for user A talking to user B, A's target is B
    and B's target is A.  ``sender_id`` is the actual sender, so group-style
    code can use the same ``is_self`` check.
    """

    conversation_id: str
    sender_id: str
    target_id: str
    object_name: str
    text: str | None = None
    content: dict[str, Any] | None = None
    message_uid: str | None = None
    sent_at: int | None = None
    is_self: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def peer_id(self) -> str:
        """Alias for the other side of the conversation."""
        return self.conversation_id

    @property
    def image(self) -> ImageMedia | None:
        """Parsed image metadata for ``RC:ImgMsg``, without fetching it."""
        if self.object_name not in IMAGE_OBJECT_NAMES:
            return None
        return image_media_from_content(self.content)

    @property
    def voice(self) -> VoiceMedia | None:
        """Parsed voice metadata for ``RC:HQVCMsg``/``RC:VcMsg``."""
        if self.object_name not in VOICE_OBJECT_NAMES:
            return None
        return voice_media_from_content(self.content)

    @property
    def media(self) -> ImageMedia | VoiceMedia | None:
        """Return parsed image or voice metadata, if this is a media message."""
        return self.image or self.voice

    @property
    def image_url(self) -> str | None:
        """Safe convenience URL for image content, when present."""
        image = self.image
        return image.url if image else None

    @property
    def voice_url(self) -> str | None:
        """Safe convenience URL for voice content, when present."""
        voice = self.voice
        return voice.url if voice else None


class GroupRole(IntEnum):
    """RongCloud group member role values.

    The server is still the authority for every action. These values let a
    caller make a cheap pre-check before attempting a management operation.
    """

    UNDEFINED = 0
    NORMAL = 1
    MANAGER = 2
    OWNER = 3

    @classmethod
    def from_value(cls, value: object) -> "GroupRole":
        try:
            return cls(int(value))
        except (TypeError, ValueError):
            return cls.UNDEFINED


@dataclass(slots=True)
class GroupMember:
    user_id: int
    nick_name: str
    role: int
    pic_url: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> GroupMember | None:
        if not data:
            return None
        return cls(
            user_id=int(data.get("userId", 0)),
            nick_name=data.get("nickName") or data.get("userName") or "",
            role=int(data.get("role", data.get("identity", 0)) or 0),
            pic_url=data.get("picUrl") or data.get("pic"),
        )

    @property
    def group_role(self) -> GroupRole:
        return GroupRole.from_value(self.role)

    @property
    def is_owner(self) -> bool:
        return self.group_role is GroupRole.OWNER

    @property
    def is_admin(self) -> bool:
        return self.group_role in (GroupRole.MANAGER, GroupRole.OWNER)


@dataclass(slots=True)
class RankEntry:
    """One leaderboard row.

    `score` is kept as a Python integer, so simulator games with values
    larger than 64 bits are represented exactly. `display_value` is the
    server-formatted compact string such as `99.99Y`.
    """

    user_id: int
    nick_name: str
    rank: int
    score: int
    level: int
    pic_url: str | None = None
    display_value: str | None = None
    vip: int = 0
    avatar_frame: str | None = None
    colorful_nick_name: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> RankEntry | None:
        if not data:
            return None
        score = int(data.get("score", data.get("integral", 0)))
        return cls(
            user_id=int(data.get("userId", 0)),
            nick_name=data.get("nickName", ""),
            rank=int(data.get("rank", 0)),
            score=score,
            level=int(data.get("level", 0)),
            pic_url=data.get("picUrl") or data.get("headPic"),
            display_value=data.get("displayValue") or (str(score) if score else None),
            vip=int(data.get("vip", 0) or 0),
            avatar_frame=data.get("avatarFrame"),
            colorful_nick_name=data.get("colorfulNickName"),
        )


@dataclass(slots=True)
class SignInStatus:
    signed: bool
    days: int
    rewards: list[dict[str, Any]] = field(default_factory=list)
    next_reward: dict[str, Any] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> SignInStatus | None:
        if not data:
            return None
        signed = bool(data.get("signed", data.get("todaySigned", False)))
        return cls(
            signed=signed,
            days=int(data.get("days", 0)),
            rewards=data.get("rewards") or [],
            next_reward=data.get("nextReward"),
        )


@dataclass(slots=True)
class TaskInfo:
    task_id: int
    name: str
    description: str
    progress: int
    target: int
    completed: bool
    claimed: bool
    reward: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> TaskInfo | None:
        if not data:
            return None
        return cls(
            task_id=int(data.get("id", 0)),
            name=data.get("name", ""),
            description=data.get("description", ""),
            progress=int(data.get("progress", 0)),
            target=int(data.get("target", 0)),
            completed=bool(data.get("completed", False)),
            claimed=bool(data.get("claimed", False)),
            reward=data.get("reward") or {},
        )


@dataclass(slots=True)
class RongCloudToken:
    token: str
    nav_domain: str
    cfg_domain: str

    @classmethod
    def from_string(cls, s: str | None) -> RongCloudToken | None:
        if not s or "@" not in s:
            return None
        body, rest = s.split("@", 1)
        parts = rest.split(";")
        nav_domain = parts[0] if len(parts) > 0 else ""
        cfg_domain = parts[1] if len(parts) > 1 else ""
        return cls(token=body, nav_domain=nav_domain, cfg_domain=cfg_domain)