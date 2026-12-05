"""Minimal command bot using the bgapi command framework."""

from bgapi_client import Bot, Context


def main() -> None:
    from bgapi_client import BmgAccount

    account = BmgAccount.from_env()
    if not account.login():
        raise SystemExit("login failed")

    bot = Bot(account, prefix="!")

    @bot.command(name="ping", brief="Check whether the bot is awake")
    async def ping(ctx: Context) -> None:
        await ctx.reply("pong")

    @bot.command(name="echo", brief="Echo text")
    async def echo(ctx: Context, *words: str) -> None:
        await ctx.send(" ".join(words))

    bot.run()


if __name__ == "__main__":
    main()
