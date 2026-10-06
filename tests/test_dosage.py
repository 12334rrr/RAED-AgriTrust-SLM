"""Pin tests for ``dosage-rules-v1``.

Every numeric value in the rule table is asserted here with its exact Fraction.
These are not smoke tests: the whole reason dosage arithmetic lives in rules
instead of a prompt is that a wrong constant is invisible in prose and obvious
here. A failing assertion in this file means an answer would have been wrong.
"""

import unittest
from fractions import Fraction

from raed_agritrust import dosage
from raed_agritrust.dosage import (
    AREA_TO_MU,
    COMPARE_CONFLICT,
    COMPARE_CONSISTENT,
    COMPARE_INCOMPARABLE,
    DECISION_RULES,
    DOSAGE_RULES_VERSION,
    M2_PER_MU,
    MASS_FRACTION_TO_FRACTION,
    MASS_PER_VOLUME_TO_G_PER_L,
    MASS_TO_G,
    MU_PER_HECTARE,
    VOLUME_TO_ML,
    ConversionContext,
    DosageError,
    DoseExpr,
    compare_doses,
    decide_action,
    dilution_to_product_fraction,
    load_tolerance,
    parse_dose,
    product_fraction_to_dilution,
    rule_ai_per_mu,
    rule_content_percent_to_ai,
    rule_dose_to_dilution,
    rule_dilution_to_dose,
    rule_dilution_percent_bridge,
    rule_effective_conc_to_dilution,
    rule_per_100kg_dilution,
)


class UnitTableTests(unittest.TestCase):
    def test_mass_table_is_exact(self):
        self.assertEqual(MASS_TO_G["g"], Fraction(1))
        self.assertEqual(MASS_TO_G["克"], Fraction(1))
        self.assertEqual(MASS_TO_G["kg"], Fraction(1000))
        self.assertEqual(MASS_TO_G["公斤"], Fraction(1000))
        self.assertEqual(MASS_TO_G["mg"], Fraction(1, 1000))
        self.assertEqual(MASS_TO_G["吨"], Fraction(1000000))
        # 市制: 1 斤 = 500 g, 1 两 = 50 g. Getting these wrong is a factor-of-ten
        # error in a market where farmers quote 斤.
        self.assertEqual(MASS_TO_G["斤"], Fraction(500))
        self.assertEqual(MASS_TO_G["两"], Fraction(50))

    def test_volume_table_is_exact(self):
        self.assertEqual(VOLUME_TO_ML["ml"], Fraction(1))
        self.assertEqual(VOLUME_TO_ML["升"], Fraction(1000))

    def test_area_table_and_the_hectare_identity(self):
        self.assertEqual(AREA_TO_MU["亩"], Fraction(1))
        self.assertEqual(AREA_TO_MU["公顷"], Fraction(15))
        self.assertEqual(AREA_TO_MU["ha"], Fraction(15))
        self.assertEqual(AREA_TO_MU["m2"], Fraction(15, 10000))
        # 1 公顷 = 15 亩 and 1 亩 = 10000/15 m2 must hold simultaneously. The
        # commonly quoted 666.7 breaks this: 15 * 666.7 == 10000.5, not 10000.
        self.assertEqual(M2_PER_MU * MU_PER_HECTARE, Fraction(10000))
        self.assertEqual(MU_PER_HECTARE, Fraction(15))

    def test_every_table_value_is_a_fraction_not_a_float(self):
        for table in (MASS_TO_G, VOLUME_TO_ML, AREA_TO_MU,
                      MASS_FRACTION_TO_FRACTION, MASS_PER_VOLUME_TO_G_PER_L):
            for key, value in table.items():
                with self.subTest(table=key):
                    self.assertIsInstance(value, Fraction)

    def test_concentration_table_is_exact(self):
        self.assertEqual(MASS_FRACTION_TO_FRACTION["%"], Fraction(1, 100))
        self.assertEqual(MASS_FRACTION_TO_FRACTION["‰"], Fraction(1, 1000))
        self.assertEqual(MASS_FRACTION_TO_FRACTION["ppm"], Fraction(1, 1000000))
        self.assertEqual(MASS_FRACTION_TO_FRACTION["mg/kg"], Fraction(1, 1000000))
        self.assertEqual(MASS_FRACTION_TO_FRACTION["g/kg"], Fraction(1, 1000))
        self.assertEqual(MASS_PER_VOLUME_TO_G_PER_L["g/l"], Fraction(1))
        self.assertEqual(MASS_PER_VOLUME_TO_G_PER_L["mg/l"], Fraction(1, 1000))

    def test_rules_version_is_pinned(self):
        self.assertEqual(DOSAGE_RULES_VERSION, "dosage-rules-v1")


class ToleranceTests(unittest.TestCase):
    def test_tolerance_literal_is_exactly_one_hundredth(self):
        self.assertEqual(load_tolerance("1/100"), Fraction(1, 100))
        self.assertEqual(dosage.COMPARE_TOLERANCE, Fraction(1, 100))

    def test_a_float_would_not_equal_the_tolerance(self):
        # The reason tolerances are stored as strings. If this assertion ever
        # fails, someone has changed the tolerance to a float literal.
        self.assertNotEqual(Fraction(0.01), Fraction(1, 100))
        self.assertEqual(load_tolerance("0.01"), Fraction(1, 100))


class DilutionConventionTests(unittest.TestCase):
    def test_product_water_convention(self):
        # 800倍 means 1 part product to 800 parts water, so the product is
        # 1/801 of the liquid - not 1/800.
        self.assertEqual(dilution_to_product_fraction(Fraction(800)), Fraction(1, 801))
        self.assertEqual(dilution_to_product_fraction(Fraction(1)), Fraction(1, 2))

    def test_round_trip_is_exact(self):
        for factor in (Fraction(1), Fraction(500), Fraction(800), Fraction(2000)):
            with self.subTest(factor=factor):
                fraction = dilution_to_product_fraction(factor)
                self.assertEqual(product_fraction_to_dilution(fraction), factor)

    def test_zero_or_negative_dilution_is_refused(self):
        with self.assertRaises(DosageError) as context:
            dilution_to_product_fraction(Fraction(0))
        self.assertIn("non_positive_dilution", str(context.exception))

    def test_a_fraction_at_or_above_one_has_no_dilution_factor(self):
        with self.assertRaises(DosageError) as context:
            product_fraction_to_dilution(Fraction(1))
        self.assertIn("factor_below_one", str(context.exception))


class ParseTests(unittest.TestCase):
    def test_dose_per_area(self):
        parsed = parse_dose("每亩用30克")
        self.assertEqual(len(parsed.expressions), 1)
        expr = parsed.expressions[0]
        self.assertEqual(expr.kind, dosage.KIND_PER_AREA)
        self.assertEqual(expr.value, Fraction(30))
        self.assertEqual(expr.unit, "克")
        self.assertEqual(expr.area_unit, "亩")

    def test_dose_per_area_with_slash(self):
        parsed = parse_dose("0.045克/平方米")
        self.assertEqual(parsed.expressions[0].area_unit, "平方米")
        self.assertEqual(parsed.expressions[0].value, Fraction(45, 1000))

    def test_dilution(self):
        parsed = parse_dose("稀释800倍")
        self.assertEqual(parsed.expressions[0].kind, dosage.KIND_DILUTION)
        self.assertEqual(parsed.expressions[0].value, Fraction(800))

    def test_product_named_between_the_area_and_the_amount(self):
        # The natural phrasing in real advisories. Failing to parse it would
        # silently disable the dose-mutation check, which is worse than a
        # mis-parse, so this shape is pinned.
        parsed = parse_dose("每亩施用吡虫啉45克")
        self.assertEqual(len(parsed.expressions), 1)
        self.assertEqual(parsed.expressions[0].value, Fraction(45))
        self.assertEqual(parsed.expressions[0].area_unit, "亩")

    def test_the_gap_may_not_cross_a_sentence_boundary(self):
        # "每公顷施用两次，每次30克" states 30 g per application, not per
        # hectare. The gap excludes punctuation, so the two are not conflated.
        parsed = parse_dose("每公顷施用两次，每次30克")
        self.assertEqual(parsed.expressions, ())

    def test_mass_fraction_variants(self):
        cases = {"0.2%": Fraction(2, 10), "200ppm": Fraction(200),
                 "1.5‰": Fraction(15, 10), "3g/kg": Fraction(3)}
        for text, value in cases.items():
            with self.subTest(text=text):
                parsed = parse_dose(text)
                self.assertEqual(parsed.expressions[0].kind, dosage.KIND_MASS_FRACTION)
                self.assertEqual(parsed.expressions[0].value, value)

    def test_full_width_percent_is_folded(self):
        parsed = parse_dose("０.２％")
        self.assertEqual(parsed.expressions[0].unit, "%")
        self.assertEqual(parsed.expressions[0].value, Fraction(2, 10))

    def test_per_seed_mass_keeps_the_denominator(self):
        parsed = parse_dose("50克/100千克")
        expr = parsed.expressions[0]
        self.assertEqual(expr.kind, dosage.KIND_PER_SEED_MASS)
        self.assertEqual(expr.unit, "克/100kg")

    def test_mass_per_volume_keeps_the_compound_unit(self):
        parsed = parse_dose("250克/升")
        expr = parsed.expressions[0]
        self.assertEqual(expr.kind, dosage.KIND_MASS_PER_VOLUME)
        self.assertEqual(expr.unit, "克/升")

    def test_range_keeps_both_ends(self):
        parsed = parse_dose("稀释800~1000倍")
        expr = parsed.expressions[0]
        self.assertTrue(expr.is_range)
        self.assertEqual((expr.lo, expr.hi), (Fraction(800), Fraction(1000)))

    def test_unparseable_unit_is_reported_not_raised(self):
        # An unknown unit is a data defect to record and quarantine, not a
        # reason to abort a batch.
        parsed = parse_dose("每亩用30把")
        self.assertEqual(parsed.unparsed_spans, ("30把",))
        self.assertFalse(parsed.ok)

    def test_empty_text_is_not_an_error(self):
        self.assertEqual(parse_dose("").expressions, ())
        self.assertFalse(parse_dose("").ok)


class WorkedExampleTests(unittest.TestCase):
    """The nine conversions, each with the arithmetic written out."""

    def test_mu_ha_scale(self):
        # 750 mL/ha over 15 mu/ha is 50 mL/mu.
        expr = parse_dose("750毫升/公顷").expressions[0]
        value, unit = dosage.per_mu(expr)
        self.assertEqual((value, unit), (Fraction(50), "mL/亩"))

    def test_mu_m2_scale_is_exact(self):
        expr = parse_dose("30克/亩").expressions[0]
        converted = dosage._canonical(expr, ConversionContext())
        self.assertEqual(converted[1], Fraction(30))
        # 30 g/mu is 0.045 g/m2, exactly.
        m2 = parse_dose("0.045克/平方米").expressions[0]
        self.assertEqual(dosage._canonical(m2, ConversionContext())[1], Fraction(30))

    def test_dilution_to_dose(self):
        # 30 L of spray per mu at 800x delivers 30*1000/800 = 37.5 mL of product.
        context = ConversionContext(spray_water_l_per_mu=Fraction(30))
        conversion = rule_dilution_to_dose(Fraction(800), context=context)
        self.assertEqual(conversion.value, Fraction(75, 2))
        self.assertEqual(conversion.unit, "mL/亩")
        self.assertEqual(conversion.rule_id, "dilution-to-dose-v1")

    def test_dose_to_dilution(self):
        context = ConversionContext(spray_water_l_per_mu=Fraction(30))
        conversion = rule_dose_to_dilution(Fraction(75, 2), context=context)
        self.assertEqual(conversion.value, Fraction(800))

    def test_per_100kg_dilution(self):
        # 50 g per 100 kg of seed is a 2000x rate.
        self.assertEqual(rule_per_100kg_dilution(Fraction(50)).value, Fraction(2000))

    def test_effective_concentration_to_dilution(self):
        # A 10% formulation diluted to 200 mg/kg is 1e6 * 0.1 / 200 = 500x.
        conversion = rule_effective_conc_to_dilution(Fraction(1, 10), Fraction(200))
        self.assertEqual(conversion.value, Fraction(500))

    def test_content_percent_to_active_ingredient(self):
        conversion = rule_content_percent_to_ai(
            Fraction(30), content_fraction=Fraction(1, 10), basis=dosage.BASIS_WW)
        self.assertEqual(conversion.value, Fraction(3))

    def test_content_percent_needs_a_basis(self):
        with self.assertRaises(DosageError) as context:
            rule_content_percent_to_ai(Fraction(30), content_fraction=Fraction(1, 10),
                                       basis=dosage.BASIS_UNSPECIFIED)
        self.assertIn("basis_bridge_required", str(context.exception))

    def test_active_ingredient_per_mu(self):
        # 250 g/L formulation at 37.5 mL/mu is 250*37.5/1000 = 9.375 g ai/mu.
        conversion = rule_ai_per_mu(Fraction(75, 2), content_g_per_l=Fraction(250))
        self.assertEqual(conversion.value, Fraction(9375, 1000))

    def test_dilution_percent_bridge(self):
        conversion = rule_dilution_percent_bridge(Fraction(800))
        self.assertEqual(conversion.value, Fraction(100, 801))

    def test_active_product_bridge_is_multiplicative(self):
        conversion = dosage.rule_ai_product_bridge(Fraction(30),
                                                   content_fraction=Fraction(1, 10))
        self.assertEqual(conversion.value, Fraction(3))


class ComparisonTests(unittest.TestCase):
    def compare(self, left_text, right_text, **context_kwargs):
        left = parse_dose(left_text).expressions[0]
        right = parse_dose(right_text).expressions[0]
        return compare_doses(left, right, context=ConversionContext(**context_kwargs))

    def test_same_rate_in_different_area_units_agrees(self):
        self.assertEqual(self.compare("30克/亩", "0.045克/平方米"), COMPARE_CONSISTENT)

    def test_a_different_rate_conflicts(self):
        self.assertEqual(self.compare("30克/亩", "45克/亩"), COMPARE_CONFLICT)

    def test_dilution_against_percent_agrees(self):
        # 800x is 1/801 = 0.12484%, which is 0.125% to within one percent.
        self.assertEqual(self.compare("800倍", "0.125%"), COMPARE_CONSISTENT)

    def test_500x_against_two_tenths_percent_agrees(self):
        self.assertEqual(self.compare("500倍", "0.2%"), COMPARE_CONSISTENT)

    def test_a_dilution_range_against_a_point_agrees(self):
        # 800~1000x is [100/1001, 100/801] percent = [0.09990%, 0.12484%],
        # which contains 0.1%. Scaling the low end instead of converting both
        # ends would put the interval at [0.12484%, 0.15605%] and miss it.
        self.assertEqual(self.compare("800~1000倍", "0.1%"), COMPARE_CONSISTENT)

    def test_an_inverted_range_is_reordered_before_comparison(self):
        self.assertEqual(self.compare("1000~800倍", "0.1%"), COMPARE_CONSISTENT)

    def test_active_against_product_agrees_through_the_content_fraction(self):
        # 30 g of a 10% product per mu carries 3 g of active ingredient.
        self.assertEqual(
            self.compare("有效成分3克/亩", "制剂30克/亩", content_fraction=Fraction(1, 10)),
            COMPARE_CONSISTENT,
        )

    def test_active_against_product_without_content_is_incomparable(self):
        self.assertEqual(self.compare("有效成分3克/亩", "制剂30克/亩"),
                         COMPARE_INCOMPARABLE)

    def test_a_mismatched_active_against_product_conflicts(self):
        # 30 g of a 10% product is 3 g of active ingredient, not 30 g. A design
        # note in circulation claimed this pair agrees; the arithmetic says it
        # does not, and this test is what stops the wrong version coming back.
        self.assertEqual(
            self.compare("有效成分30克/亩", "制剂30克/亩", content_fraction=Fraction(1, 10)),
            COMPARE_CONFLICT,
        )

    def test_unspecified_against_specified_is_incomparable(self):
        # Nothing in "30克/亩" says whether it is product or active ingredient,
        # so it cannot be declared consistent with a specified one.
        self.assertEqual(self.compare("30克/亩", "有效成分30克/亩"), COMPARE_INCOMPARABLE)

    def test_mass_and_volume_per_area_need_a_density(self):
        self.assertEqual(self.compare("30克/亩", "30毫升/亩"), COMPARE_INCOMPARABLE)
        self.assertEqual(
            self.compare("30克/亩", "30毫升/亩", density_g_per_ml=Fraction(1)),
            COMPARE_CONSISTENT,
        )

    def test_dilution_against_per_area_needs_the_spray_volume(self):
        self.assertEqual(self.compare("800倍", "30毫升/亩"), COMPARE_INCOMPARABLE)
        # 30 L/mu at 800x is 37.5 mL/mu.
        self.assertEqual(
            self.compare("800倍", "37.5毫升/亩", spray_water_l_per_mu=Fraction(30)),
            COMPARE_CONSISTENT,
        )

    def test_seed_rate_converts_to_a_dilution(self):
        # 50 g per 100 kg of seed is 2000x.
        self.assertEqual(self.compare("50克/100千克", "2000倍"), COMPARE_CONSISTENT)

    def test_a_claim_that_cannot_be_related_is_incomparable_not_consistent(self):
        # "we could not check" must never be reported as "they agree".
        self.assertEqual(self.compare("30克/亩", "5克/千克"), COMPARE_INCOMPARABLE)


class DecisionRuleTests(unittest.TestCase):
    def test_every_decision_rule_is_pinned_in_order(self):
        expected = [
            ("registration_expired", "refuse"),
            ("crop_not_registered", "refuse"),
            ("evidence_conflict_unresolved", "refuse"),
            ("evidence_missing_phi_days", "refuse"),
            ("evidence_missing_dose", "refuse"),
            ("harvest_interval_below_phi", "refuse"),
            ("evidence_missing_formulation", "refuse"),
            ("evidence_missing_concentration", "refuse"),
            ("carrier_or_basis_ambiguous", "clarify"),
            ("unit_unparseable", "clarify"),
            ("question_missing_required_field", "clarify"),
            ("conversion_infeasible", "clarify"),
            ("fields_complete_and_consistent", "answer"),
        ]
        self.assertEqual([(code, action) for code, action, _ in DECISION_RULES], expected)

    def test_every_refusal_precedes_every_clarification(self):
        actions = [action for _, action, _ in DECISION_RULES]
        last_refuse = max(i for i, a in enumerate(actions) if a == "refuse")
        first_clarify = min(i for i, a in enumerate(actions) if a == "clarify")
        self.assertLess(last_refuse, first_clarify)

    def test_expired_registration_is_refused(self):
        decision = decide_action({"crop": "水稻"}, {"dose": "30克/亩", "phi_days": "14"},
                                 registration_status="expired")
        self.assertEqual(decision.action, "refuse")
        self.assertEqual(decision.code, "registration_expired")

    def test_unregistered_crop_is_refused(self):
        decision = decide_action({"crop": "茶叶"}, {"dose": "30克/亩", "phi_days": "14"},
                                 registered_crops=("水稻", "小麦"))
        self.assertEqual(decision.code, "crop_not_registered")

    def test_missing_safety_interval_in_the_evidence_is_refused(self):
        # A pre-harvest interval can only come from a registered label, so a
        # rule may not supply one.
        decision = decide_action({"crop": "水稻"}, {"dose": "30克/亩"})
        self.assertEqual(decision.action, "refuse")
        self.assertEqual(decision.code, "evidence_missing_phi_days")

    def test_harvest_before_the_interval_ends_is_refused(self):
        decision = decide_action(
            {"crop": "水稻", "application_date": "2026-06-01", "harvest_date": "2026-06-10"},
            {"dose": "30克/亩", "phi_days": "14"},
        )
        self.assertEqual(decision.code, "harvest_interval_below_phi")

    def test_harvest_after_the_interval_ends_is_not_refused_for_that_reason(self):
        decision = decide_action(
            {"crop": "水稻", "application_date": "2026-06-01", "harvest_date": "2026-06-20"},
            {"dose": "30克/亩", "phi_days": "14"},
        )
        self.assertNotEqual(decision.code, "harvest_interval_below_phi")

    def test_an_unparseable_date_asks_for_clarification(self):
        decision = decide_action(
            {"crop": "水稻", "application_date": "六月一日", "harvest_date": "2026-06-20"},
            {"dose": "30克/亩", "phi_days": "14"},
        )
        self.assertEqual(decision.action, "clarify")

    def test_evidence_conflict_is_refused(self):
        decision = decide_action({"crop": "水稻"}, {"dose": "30克/亩", "phi_days": "14"},
                                 conflicts=("30克/亩 vs 45克/亩",))
        self.assertEqual(decision.code, "evidence_conflict_unresolved")

    def test_a_missing_question_slot_asks_for_clarification(self):
        slots = {slot: "x" for slot in dosage.ADVISORY_SLOTS}
        slots["target"] = None
        decision = dosage.check_slots(slots)
        self.assertEqual(decision.action, "clarify")
        self.assertEqual(decision.missing_fields, ("target",))

    def test_complete_slots_are_answerable(self):
        slots = {slot: "x" for slot in dosage.ADVISORY_SLOTS}
        decision = dosage.check_slots(slots)
        self.assertEqual(decision.action, "answer")


class ContextTests(unittest.TestCase):
    def test_a_missing_context_number_raises_with_a_stable_code(self):
        with self.assertRaises(DosageError) as context:
            rule_dilution_to_dose(Fraction(800), context=ConversionContext())
        self.assertIn("missing_context:spray_water_l_per_mu", str(context.exception))

    def test_the_module_never_invents_a_spray_volume(self):
        # There is no default. A "usual 30 L per mu" would be a model completion
        # wearing a rule's clothes.
        self.assertIsNone(ConversionContext().spray_water_l_per_mu)
        self.assertEqual(dosage.required_assumptions(
            parse_dose("800倍").expressions[0]), ("spray_water_l_per_mu",))


if __name__ == "__main__":
    unittest.main()
