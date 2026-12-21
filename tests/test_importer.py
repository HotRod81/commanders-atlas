import json
import tempfile
import unittest

from pathlib import Path

from import_scryfall import build, is_land, cents


class ImporterTests(unittest.TestCase):

    def test_land_faces_and_prices(self):

        self.assertTrue(
            is_land({
                "type_line": "Creature — Human",
                "card_faces": [
                    {"type_line": "Land"}
                ]
            })
        )

        self.assertFalse(
            is_land({
                "type_line": "Creature — Human"
            })
        )

        self.assertEqual(cents("1.23"), 123)
        self.assertIsNone(cents(None))

    def test_grouping(self):

        cards = [
            {
                "id": "p1",
                "oracle_id": "o1",
                "name": "Sample Land",
                "type_line": "Land",
                "lang": "en",
                "prices": {"usd": "1.25"}
            },
            {
                "id": "p2",
                "oracle_id": "o1",
                "name": "Sample Land",
                "type_line": "Land",
                "lang": "en",
                "prices": {"usd": "2.00"}
            },
            {
                "id": "n1",
                "oracle_id": "o2",
                "name": "Sample Creature",
                "type_line": "Creature — Test",
                "lang": "en"
            },
            {
                "id": "foreign1",
                "oracle_id": "o3",
                "name": "Foreign Sample Land",
                "type_line": "Land",
                "lang": "ja",
                "prices": {"usd": "3.00"}
            }
        ]

        with tempfile.TemporaryDirectory() as temp:

            root = Path(temp)

            fixture = root / "fixture.jsonl"

            fixture.write_text(
                "\n".join(json.dumps(card) for card in cards),
                encoding="utf-8"
            )

            manifest = build(
                fixture,
                root / "out"
            )

            self.assertEqual(
                manifest["counts"]["unique_land_identities"],
                1
            )

            self.assertEqual(
                manifest["counts"]["printing_records"],
                2
            )

            self.assertEqual(
                manifest["counts"]["non_english_skipped"],
                1
            )

            lands = json.loads(
                (root / "out" / "lands.json").read_text()
            )

            prints = json.loads(
                (root / "out" / "printings.json").read_text()
            )

            self.assertEqual(
                lands[0]["printing_ids"],
                ["p1", "p2"]
            )

            self.assertEqual(
                prints[0]["prices"]["usd"],
                125
            )

            self.assertTrue(
                all(
                    printing["lang"] == "en"
                    for printing in prints
                )
            )


if __name__ == "__main__":
    unittest.main()
