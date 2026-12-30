"""Run from the repo folder: python3 -m unittest discover tests"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skill/weekly-meal-plan/scripts"))
from common import KNOWN, RULES, merge, make_scanner

BLOCKED = {
    "gluten": ["2 cups all-purpose flour", "1 cup soy sauce", "8 flour tortillas", "1 lb spaghetti"],
    "nuts": ["1/2 cup chopped pecans", "2 Tbsp peanut butter", "1/4 cup pesto"],
    "eggs": ["2 large eggs", "1/2 cup mayonnaise", "egg noodles"],
    "dairy": ["1 cup milk", "2 Tbsp butter", "1 cup shredded cheddar", "sour cream", "coconut milk and 1 cup milk"],
    "soy": ["3 Tbsp tamari", "1 block firm tofu"],
    "fish": ["1 lb salmon", "1 Tbsp fish sauce", "1 tsp Worcestershire sauce"],
    "shellfish": ["1 lb shrimp", "2 Tbsp oyster sauce", "8 oz crabmeat"],
    "sesame": ["1 tsp sesame oil", "2 Tbsp tahini"],
}
ALLOWED = {
    "gluten": ["2 cups gluten-free flour", "3 Tbsp GF tamari", "1 cup rice flour", "8 oz rice noodles"],
    "nuts": ["1 tsp nutmeg", "1 can water chestnuts", "1 butternut squash", "nut-free pesto"],
    "eggs": ["1 eggplant", "egg-free mayo"],
    "dairy": ["1 can coconut milk", "2 Tbsp peanut butter", "1 can butter beans", "1/4 tsp cream of tartar", "dairy-free cheddar", "1 butternut squash"],
    "soy": ["2 Tbsp coconut aminos"],
    "fish": ["1 lb shrimp"],
    "shellfish": ["8 oz oyster mushrooms", "1 lb salmon"],
    "sesame": ["1 Tbsp olive oil"],
}


def blocked(line, **house):
    return any(lvl == "block" for lvl, _, _ in make_scanner(merge({"household": house}))([line]))


class Checks(unittest.TestCase):
    def test_blocked(self):
        for food, lines in BLOCKED.items():
            for line in lines:
                with self.subTest(food=food, line=line):
                    self.assertTrue(blocked(line, avoid=[food]))

    def test_allowed(self):
        for food, lines in ALLOWED.items():
            for line in lines:
                with self.subTest(food=food, line=line):
                    self.assertFalse(blocked(line, avoid=[food]))

    def test_every_food_has_rules(self):
        self.assertEqual(set(KNOWN), {r[0] for r in RULES})
        self.assertEqual(set(KNOWN), set(BLOCKED))

    def test_custom_words(self):
        self.assertTrue(blocked("8 oz Mushrooms, sliced", avoid_words={"mushrooms": ["mushroom"]}))

    def test_nothing_avoided_flags_nothing(self):
        self.assertFalse(blocked("2 eggs and peanut butter"))

    def test_mistakes_are_errors(self):
        for house in ({"avoid": ["glutten"]}, {"avoids": ["gluten"]}, {"avoid_words": {"kiwi": []}}):
            with self.subTest(house=house), self.assertRaises(ValueError):
                merge({"household": house})


if __name__ == "__main__":
    unittest.main()
