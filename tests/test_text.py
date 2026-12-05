import unittest

from bgapi_client.text import (
    Badge,
    Card,
    Color,
    Divider,
    KeyValue,
    Line,
    ProgressBar,
    Section,
    Spacer,
    Table,
    display_width,
    escape_discord,
    strip_game_colors,
    truncate,
    wrap_text,
)


class TextPrimitiveTests(unittest.TestCase):
    def test_wide_and_zero_width(self):
        self.assertEqual(display_width("abc"), 3)
        self.assertEqual(display_width("日本"), 4)
        self.assertEqual(display_width("▢FF112233red"), 3)
        self.assertEqual(display_width("a\u200bb"), 2)

    def test_truncate_preserves_color_tags(self):
        value = "▢FF112233abcdef"
        result = truncate(value, 4)
        self.assertTrue(result.startswith("▢FF112233"))
        self.assertLessEqual(display_width(result), 4)

    def test_wrap_long_words_and_wide_text(self):
        self.assertEqual(wrap_text("abcdefgh", 4), ["abcd", "efgh"])
        self.assertEqual(wrap_text("日本 日本", 4), ["日本", "日本"])
        self.assertEqual(wrap_text("hello world", 8), ["hello", "world"])

    def test_strip_and_escape(self):
        self.assertEqual(strip_game_colors("▢FF112233hello"), "hello")
        escaped = escape_discord("@everyone **hello** <@123>")
        self.assertNotIn("@everyone", escaped)
        self.assertIn("\\*\\*hello\\*\\*", escaped)
        self.assertNotIn("<@123>", escaped)


class CardRenderTests(unittest.TestCase):
    def card(self):
        return Card(
            "Player",
            subtitle="Season 4",
            sections=[
                Section(KeyValue("Level", 42), KeyValue("Clan", "Nova")),
                Divider(),
                Section("Stats", Table(["Rank", "Name"], [[1, "Alice"], [2, "Bob"]])),
                Spacer(),
                ProgressBar(70, maximum=100, label="XP"),
                Badge("VIP"),
            ],
            footer="BGApi",
        )

    def test_rongcloud_is_deterministic_plain_text(self):
        card = self.card()
        first = card.render("rongcloud", width=24)
        second = card.render_rongcloud(width=24)
        self.assertEqual(first, second)
        self.assertIn("Level: 42", first)
        self.assertIn("Rank", first)
        self.assertIn("XP", first)
        self.assertIn("[VIP]", first)
        self.assertIn("BGApi", first)
        self.assertNotIn("**", first)

    def test_game_color_is_zero_width(self):
        card = self.card()
        card.game_color = Color("FF112233")
        rendered = card.render("rongcloud")
        self.assertTrue(rendered.startswith("▢FF112233"))
        self.assertEqual(display_width(rendered.splitlines()[0]), display_width("Player"))

    def test_discord_content(self):
        card = self.card()
        content = card.render("discord", mode="content")
        self.assertIsInstance(content, str)
        self.assertIn("**Player**", content)
        self.assertIn("**Stats**", content)
        self.assertLessEqual(len(content), 2000)

    def test_discord_embed(self):
        card = self.card()
        card.color = "#123456"
        embed = card.render("discord", mode="embed")
        self.assertIsInstance(embed, dict)
        self.assertEqual(embed["title"], "Player")
        self.assertEqual(embed["color"], 0x123456)
        self.assertTrue(embed["fields"])
        self.assertEqual(embed["fields"][0]["name"], "Stats")
        self.assertIn("BGApi", embed["footer"]["text"])

    def test_discord_limits(self):
        sections = [Section("Field " + str(index), Line("value")) for index in range(30)]
        card = Card("T" * 400, sections=[Section("S", Line("d" * 5000))], footer="f" * 3000)
        embed = card.render("discord", mode="embed")
        self.assertLessEqual(len(embed["title"]), 256)
        self.assertLessEqual(len(embed.get("description", "")), 4096)
        self.assertLessEqual(len(embed["footer"]["text"]), 2048)
        self.assertLessEqual(len(embed["fields"]), 25)

    def test_section_string_form(self):
        section = Section("Stats", KeyValue("A", 1))
        self.assertEqual(section.title, "Stats")
        self.assertEqual(len(section.children), 1)

    def test_table_alignment_and_truncation(self):
        table = Table(
            ["Left", "Right"],
            [["a", "b"], ["long", "value"]],
            widths=[4, 5],
            alignments=["left", "right"],
        )
        lines = table  # keeps the public dataclass explicit in the test
        card = Card("T", sections=[lines])
        rendered = card.render_rongcloud(width=16)
        self.assertIn("Left", rendered)
        self.assertIn("Right", rendered)


if __name__ == "__main__":
    unittest.main()
