# Text layouts

`bgapi_client.text` is an optional, dependency-free layout layer. Author a card
once and render it for Blockman GO chat or Discord.

```python
from bgapi_client.text import Card, Section, KeyValue, Divider, Table

card = Card(
    title="Player",
    sections=[
        Section(KeyValue("Level", 42), KeyValue("Clan", "Nova")),
        Divider(),
        Section("Stats", Table(
            columns=["Rank", "Player"],
            rows=[[1, "Alice"], [2, "Bob"]],
        )),
    ],
    footer="BGApi",
)

in_game = card.render("rongcloud", width=32)
discord_message = card.render("discord", mode="content")
discord_embed = card.render("discord", mode="embed")
```

`render()` returns a string for RongCloud and content mode, and a Discord embed
dictionary for embed mode.

## Blocks

- `Card(title, sections=[...], subtitle=None, footer=None, color=None)`
- `Section(*children, title=None)`
- `Line(text)`
- `KeyValue(key, value, separator=": ")`
- `Divider(char="-", length=None)`
- `Spacer(count=1)`
- `Table(columns, rows, widths=None, alignments=None)`
- `ProgressBar(value, maximum=100, width=12, label=None)`
- `Badge(text)`

`Section("Stats", Table(...))` is shorthand for
`Section(Table(...), title="Stats")`.

## RongCloud rendering

The RongCloud renderer produces plain text only. It does not add Markdown,
heavy borders, or Discord-specific syntax.

- Default width is 32 visible columns.
- Long words are split and lines are wrapped.
- Long values are truncated with `...`.
- Game color tags such as `▢FF112233` count as zero width.
- `Card.game_color` can prefix the first line with a color tag.
- East Asian wide characters count as two columns. Emoji count conservatively.
- A short separator is used instead of a large ASCII frame.

```python
from bgapi_client.text import Card, Color, Line

card = Card(
    title="Server",
    sections=[Line("Maintenance at 18:00 UTC")],
    game_color=Color("FF8A2BFF"),
)
```

## Discord rendering

Content mode returns a string limited to 2000 characters. Embed mode returns a
dictionary and applies the current Discord limits.

- Content: 2000 characters
- Embed title: 256
- Embed description: 4096
- Embed fields: 25
- Field name: 256
- Field value: 1024
- Footer: 2048

User text is escaped so Markdown and mentions do not become active. Tables are
rendered in a code block in content mode and inside field values in embed mode.

```python
embed = card.render("discord", mode="embed")
await channel.send(embed=discord.Embed.from_dict(embed))
```

## Examples

### Leaderboard

```python
leaderboard = Card(
    title="Weekly Leaderboard",
    sections=[
        Table(
            columns=["#", "Player", "Score"],
            rows=[[1, "Alice", "9,420"], [2, "Bob", "8,100"]],
            alignments=["right", "left", "right"],
        ),
    ],
    footer="Resets Sunday",
)
```

### Shop item

```python
shop = Card(
    title="Featured Item",
    sections=[
        Section(
            KeyValue("Price", "250 gems"),
            KeyValue("Stock", "3 left"),
            Badge("Limited"),
        ),
    ],
)
```

### Event announcement

```python
event = Card(
    title="Weekend Event",
    subtitle="Double XP from Friday to Sunday",
    sections=[
        Section("Rules", Line("Play any multiplayer mode.")),
        Divider(),
        Section("Rewards", Table(
            columns=["Place", "Reward"],
            rows=[[1, "500 gems"], [2, "250 gems"]],
        )),
    ],
    footer="Have fun!",
)
```

The renderer is intentionally data-only. It does not fetch URLs, execute
content, or change the existing raw chat methods.
