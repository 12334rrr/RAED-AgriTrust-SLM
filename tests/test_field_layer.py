"""Tests for the R1 context-field layer."""

import unittest

from raed_agritrust import field_layer
from raed_agritrust.field_lexicon import ALL_VOCABULARIES


class MatcherTests(unittest.TestCase):
    def test_longest_surface_wins(self):
        matcher = field_layer.Matcher({"sweetpotato": ("sweet potato",), "potato": ("potato",)})
        found = matcher.find("sweet potato tubers, not potato")
        self.assertEqual([canonical for canonical, _, _ in found], ["sweetpotato", "potato"])

    def test_latin_surface_needs_word_boundary(self):
        matcher = field_layer.Matcher({"rice": ("rice",)})
        self.assertEqual(matcher.find("priced ricerice"), [])
        self.assertEqual(len(matcher.find("rice field")), 1)

    def test_cjk_surface_matches_without_boundaries(self):
        matcher = field_layer.Matcher({"rice": ("水稻",)})
        self.assertEqual(matcher.find("水稻田的氮肥用量")[0][0], "rice")

    def test_ambiguous_surface_is_rejected(self):
        with self.assertRaises(ValueError):
            field_layer.Matcher({"a": ("shared",), "b": ("shared",)})

    def test_distinct_canonicals_are_capped(self):
        matcher = field_layer.Matcher({"a": ("alpha",), "b": ("beta",), "c": ("gamma",)})
        self.assertEqual(len(matcher.find("alpha beta gamma alpha", limit=2)), 2)


class AnnotateTests(unittest.TestCase):
    def test_matches_carry_evidence_spans(self):
        payload = field_layer.annotate("Maize yield under rainfed conditions in Kenya", "en")
        crop = payload["fields"]["crop"]
        self.assertEqual(crop["values"], ["maize"])
        self.assertEqual(crop["evidence"][0][0], "Maize")
        self.assertEqual(payload["fields"]["region"]["values"], ["KE"])
        self.assertIn("rainfed", payload["fields"]["applicable_conditions"]["values"])

    def test_missing_slot_is_an_explicit_reason_not_a_silent_null(self):
        payload = field_layer.annotate("A study of soil texture.", "en")
        self.assertEqual(payload["fields"]["crop"]["values"], [])
        self.assertEqual(payload["fields"]["crop"]["null_reason"], field_layer.NULL_NO_MATCH)
        self.assertEqual(payload["fields"]["validity"]["null_reason"], field_layer.NULL_NO_YEAR)

    def test_unsupported_script_is_labelled_not_counted_as_no_mention(self):
        payload = field_layer.annotate("Исследование пшеницы и ячменя в условиях богары", "ru")
        self.assertFalse(payload["language"]["vocabulary_supported"])
        self.assertEqual(payload["fields"]["crop"]["null_reason"], field_layer.NULL_UNSUPPORTED)

    def test_declared_language_cannot_override_the_script(self):
        # A chunk that declares "en" while its body is Cyrillic is a declaration
        # defect; the null reason must still say "cannot read", not "no mention".
        payload = field_layer.annotate("Исследование пшеницы и ячменя", "en")
        self.assertFalse(payload["language"]["vocabulary_supported"])
        self.assertEqual(payload["fields"]["crop"]["null_reason"], field_layer.NULL_UNSUPPORTED)
        self.assertTrue(field_layer.declared_script_conflict("en", "cyrillic"))

    def test_validity_takes_the_stated_year_window(self):
        payload = field_layer.annotate("Trials ran from 2016 to 2019 in maize plots.", "en")
        self.assertEqual(payload["fields"]["validity"]["values"], [2016, 2019])
        self.assertEqual(payload["fields"]["validity"]["basis"], "years_stated_in_chunk")

    def test_implausible_year_is_not_a_validity_window(self):
        payload = field_layer.annotate("Plot 1850 of the archive.", "en")
        self.assertEqual(payload["fields"]["validity"]["values"], [])

    def test_annotation_is_deterministic(self):
        text = "Rice-wheat rotation in Bangladesh, 2018-2020, irrigated."
        self.assertEqual(field_layer.annotate(text, "en"), field_layer.annotate(text, "en"))

    def test_payload_declares_its_coordinate_system(self):
        payload = field_layer.annotate("Rice trials in 2019", "en")
        self.assertEqual(payload["text_coordinate_system"], field_layer.TEXT_COORDINATE_SYSTEM)
        self.assertEqual(payload["raw_chars"], len("Rice trials in 2019"))

    def test_full_width_characters_are_normalised(self):
        payload = field_layer.annotate("２０１９年玉米试验", "zh")
        self.assertEqual(payload["fields"]["validity"]["values"], [2019, 2019])
        self.assertEqual(payload["fields"]["crop"]["values"], ["maize"])


class VocabularyTests(unittest.TestCase):
    def test_every_vocabulary_builds(self):
        for name, vocabulary in ALL_VOCABULARIES.items():
            with self.subTest(vocabulary=name):
                self.assertGreater(field_layer.Matcher(vocabulary).size, 10)

    def test_canonical_ids_are_ascii_and_unique_per_vocabulary(self):
        for name, vocabulary in ALL_VOCABULARIES.items():
            with self.subTest(vocabulary=name):
                self.assertEqual(len(vocabulary), len(set(vocabulary)))
                for canonical in vocabulary:
                    self.assertTrue(canonical.isascii(), canonical)


if __name__ == "__main__":
    unittest.main()
