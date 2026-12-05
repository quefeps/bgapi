"""Reply to private-message commands with the shared RongCloud listener.

Install the chat dependency first::

    python -m pip install "bgapi-client[social]"

Set the usual BMG_* login values. The optional ``BMG_FRIEND_ONLY=1`` restricts
replies to the account's current cached friend list.

The listener shares the account's RongCloud session with group chat; callbacks
run on a worker thread, so replying inside ``on_message`` is safe.
"""

import os
import time

from bgapi_client import BmgAccount, DirectMessage


def main() -> None:
    account = BmgAccount.from_env()
    if not account.login():
        raise SystemExit("Blockman GO login failed")

    def on_message(message: DirectMessage) -> None:
        if message.is_self or not message.text:
            return
        if message.text.strip().lower() == "!ping":
            account.direct.send_text(message.conversation_id, "pong")

    subscription = account.direct.listen(
        on_message,
        friends_only=os.environ.get("BMG_FRIEND_ONLY", "").strip() in {"1", "true", "yes"},
    )
    if not subscription.wait_connected(timeout=15):
        subscription.stop()
        account.close()
        raise SystemExit("RongCloud listener did not connect")

    print(f"Listening for private messages as {account.nick} ({account.uid}).")
    last_error = None
    try:
        while True:
            time.sleep(1)
            error = subscription.last_error
            if error is not None and str(error) != last_error:
                last_error = str(error)
                print(f"Listener error: {error}")
    except KeyboardInterrupt:
        pass
    finally:
        subscription.stop()
        account.close()
        print("Listener stopped.")


if __name__ == "__main__":
    main()
