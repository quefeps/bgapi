from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

from . import commands, text
from .account import BmgAccount
from .client import BmgClient
from .commands import (
    BadArgument,
    Bot,
    CheckFailure,
    Command,
    CommandError,
    CommandGroup,
    CommandInvokeError,
    CommandNotFound,
    Context,
    Converter,
    Group,
    HelpCommand,
    MissingRequiredArgument,
    NoPrivateMessage,
    TooManyArguments,
    check,
    direct_only,
    group_only,
    has_group_role,
)
from .config import Config
from .crypto import TokenEncoder
from .constants import (
    API_BASE,
    DEFAULT_APP_HEADERS,
    DEVICE_POOL_URL,
    KEY_PAIRS,
    RSA_KEY,
    TIME_API,
)
from .device import DevicePool, fetch_devices
from .exceptions import (
    AuthError, BlockmangoError, CryptoError, NetworkError,
    NotFoundError, RateLimitError, SessionError, SignError, ValidationError,
)
from .media import ImageMedia, VoiceMedia
from .models import (
    AccountFriendMatch, AccountRegistration, ClanInfo, ClanMember, ClanRole, DecorationItem,
    DirectMessage, GroupInfo, GroupMember, GroupMessage, GroupRole, RankEntry, RongCloudToken, SignInStatus,
    TaskInfo,
    UserProfile, UserStats, Wardrobe,
)
from .rongcloud_listener import DirectMessageSubscription, GroupMessageSubscription, RongCloudListener
from .rongcloud_transport import RongCloudTransport, RongCloudTransportError
from .session import SessionStore, load_session, save_session
from .transport import (
    DirectMessageResult,
    DirectMessageTransport,
    DirectMessagingUnavailable,
    FunctionDirectTransport,
    FunctionGroupTransport,
    GroupMessageResult,
    GroupMessageTransport,
    GroupMessagingUnavailable,
    RecallResult,
)
from .submodules import (
    ActivityAPI, BackpackAPI, BedwarAPI, ClanAPI, DecorationAPI, DirectAPI, ExtendedAPI,
    FriendsAPI, GameAPI, GratitudeAPI, GroupAPI, MailboxAPI, NoticeAPI, PayAPI,
    RankingAPI, RemoteConfigAPI, RongCloudAPI, ShopAPI, UserAPI, VideoAPI,
)
from .time_sync import TimeSyncer, sync_time

if TYPE_CHECKING:
    from .social import SocialSnapshot, SocialState, SocialSubscription, SocialUpdate

__version__ = "0.3.0b1"

__all__ = [
    "BmgAccount", "BmgClient", "Config", "commands", "text",
    "Bot", "Command", "CommandGroup", "Group", "Context", "Converter",
    "CommandError", "CommandNotFound", "CheckFailure",
    "MissingRequiredArgument", "TooManyArguments", "BadArgument",
    "CommandInvokeError", "HelpCommand", "NoPrivateMessage",
    "check", "group_only", "direct_only", "has_group_role",
    "API_BASE", "DEFAULT_APP_HEADERS", "DEVICE_POOL_URL", "KEY_PAIRS", "RSA_KEY", "TIME_API", "TokenEncoder",
    "DevicePool", "fetch_devices",
    "AuthError", "BlockmangoError", "CryptoError", "NetworkError",
    "NotFoundError", "RateLimitError", "SessionError", "SignError", "ValidationError",
    "AccountFriendMatch", "AccountRegistration", "ClanInfo", "ClanMember", "ClanRole", "DecorationItem",
    "DirectMessage", "GroupInfo", "GroupMember", "GroupMessage", "GroupRole", "ImageMedia", "RankEntry", "RongCloudToken", "SignInStatus",
    "TaskInfo", "UserProfile", "UserStats", "VoiceMedia", "Wardrobe",
    "SessionStore", "load_session", "save_session",
    "SocialState", "SocialSnapshot", "SocialSubscription", "SocialUpdate",
    "DirectMessageResult", "DirectMessageTransport", "DirectMessagingUnavailable",
    "FunctionDirectTransport", "FunctionGroupTransport", "GroupMessageResult", "GroupMessageTransport",
    "GroupMessagingUnavailable", "RecallResult", "RongCloudTransport", "RongCloudTransportError",
    "RongCloudListener", "DirectMessageSubscription", "GroupMessageSubscription",
    "ActivityAPI", "BackpackAPI", "BedwarAPI", "ClanAPI", "DecorationAPI",
    "DirectAPI", "ExtendedAPI", "FriendsAPI", "GameAPI", "GratitudeAPI", "GroupAPI",
    "MailboxAPI", "NoticeAPI", "PayAPI", "RankingAPI", "RemoteConfigAPI",
    "RongCloudAPI", "ShopAPI", "UserAPI", "VideoAPI",
    "TimeSyncer", "sync_time",
    "__version__",
]

_SOCIAL_EXPORTS = frozenset({
    "SocialSnapshot", "SocialState", "SocialSubscription", "SocialUpdate",
})


def __getattr__(name: str):
    """Load the social module only when one of its names is requested."""
    if name in _SOCIAL_EXPORTS or name == "social":
        module = importlib.import_module(f"{__name__}.social")
        if name == "social":
            return module
        value = getattr(module, name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")