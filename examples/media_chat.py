"""Send a hosted image and voice clip to a group.

The wrapper does not upload files: pass public HTTP(S) URLs. The optional
thumbnail is a local JPEG/PNG read by this example; the library only encodes
the bytes it is given.
"""

from pathlib import Path

from bgapi_client import BmgAccount

GROUP_ID = 123456789
IMAGE_URL = "https://cdn.example/photo.jpg"
VOICE_URL = "https://cdn.example/voice.aac"


def main() -> None:
    account = BmgAccount.from_env()
    if not account.login():
        raise SystemExit("login failed")

    thumbnail_path = Path("thumbnail.jpg")
    thumbnail = thumbnail_path.read_bytes() if thumbnail_path.exists() else None

    image = account.group.send_image(
        GROUP_ID,
        IMAGE_URL,
        preview=thumbnail,
        width=128,
        height=96,
    )
    voice = account.group.send_voice(
        GROUP_ID,
        VOICE_URL,
        duration=3,
        codec="aac",
    )
    print("image", image.message_uid)
    print("voice", voice.message_uid)
    account.close()


if __name__ == "__main__":
    main()
