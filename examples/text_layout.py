"""Render one card for Blockman GO and Discord."""

from bgapi_client.text import Card, Divider, KeyValue, Section, Table


def main() -> None:
    card = Card(
        title="Player",
        sections=[
            Section(KeyValue("Level", 42), KeyValue("Clan", "Nova")),
            Divider(),
            Section("Stats", Table(
                columns=["Rank", "Player", "Score"],
                rows=[[1, "Alice", "9,420"], [2, "Bob", "8,100"]],
                alignments=["right", "left", "right"],
            )),
        ],
        footer="BGApi",
    )

    print("Blockman GO")
    print(card.render("rongcloud", width=32))
    print()
    print("Discord content")
    print(card.render("discord", mode="content"))
    print()
    print("Discord embed")
    print(card.render("discord", mode="embed"))


if __name__ == "__main__":
    main()
