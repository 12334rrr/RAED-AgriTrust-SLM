"""Dosage and unit rules for pesticide advice (``dosage-rules-v1``).

Why this module exists as rules rather than as a prompt: a dosage answer that is
off by a factor of fifteen is not a style problem, and a language model asked to
"convert 30 g/亩 to g/公顷" will usually be right and occasionally be wrong with
the same confident tone. The project rules therefore require dosage arithmetic to
be executed by testable rules, and require the model to clarify or refuse when
the fields a registered label depends on are missing.

Three decisions shape everything below.

*Exact arithmetic.* Every value is a :class:`fractions.Fraction`. The dilution
convention ``N倍 = 1 part product : N parts water`` makes a spray liquid a
fraction ``1/(N+1)`` of product, so ``800倍`` is ``100/801`` percent - a
repeating decimal. ``Fraction`` represents it exactly, ``float`` does not, and
``Decimal`` cannot divide it without a rounding decision. Tolerances are
therefore stored as strings such as ``"1/100"`` and parsed as fractions, never as
float literals: ``Fraction(0.01)`` is not ``Fraction(1, 100)``.

*Refusal over completion.* When a conversion needs a number the caller did not
supply - the spray volume per 亩, the formulation content, the density bridging
millilitres and grams - the rule raises. It never assumes "usually about 30
litres per 亩". A rule that silently supplies a missing quantity is a model
completion wearing a rule's clothes.

*Failure is a data state, not an exception.* :func:`parse_dose` reports what it
could not classify through ``unparsed_spans`` instead of raising, because
unparseable text in an evaluation item is something to record and quarantine,
not something that should abort a batch.

Standard library only and deterministic: no clock reads, no randomness.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from fractions import Fraction

DOSAGE_RULES_VERSION = "dosage-rules-v1"

# Comparison tolerance for two dosage claims that should describe the same rate.
# Stored as a fraction literal on purpose; see the module docstring.
COMPARE_TOLERANCE = Fraction(1, 100)

# 1 公顷 = 15 亩 exactly (the legal identity). The often-quoted 666.7 m2 per 亩 is
# a display rounding of 10000/15; using it would break the identity
# M2_PER_MU * 15 == 10000, so only the exact fraction is used here.
MU_PER_HECTARE = Fraction(15)
M2_PER_MU = Fraction(10000, 15)

MASS_TO_G: dict[str, Fraction] = {
    "mg": Fraction(1, 1000), "毫克": Fraction(1, 1000),
    "g": Fraction(1), "克": Fraction(1),
    "kg": Fraction(1000), "千克": Fraction(1000), "公斤": Fraction(1000),
    "t": Fraction(1000000), "吨": Fraction(1000000),
    "斤": Fraction(500), "两": Fraction(50),
}

VOLUME_TO_ML: dict[str, Fraction] = {
    "ml": Fraction(1), "毫升": Fraction(1),
    "l": Fraction(1000), "升": Fraction(1000),
}

# Area expressed as a multiple of 亩.
AREA_TO_MU: dict[str, Fraction] = {
    "m2": Fraction(15, 10000), "平方米": Fraction(15, 10000),
    "亩": Fraction(1),
    "ha": MU_PER_HECTARE, "hm2": MU_PER_HECTARE, "公顷": MU_PER_HECTARE,
}

# Mass-fraction units as a fraction of 1 (so "%" is 1/100).
MASS_FRACTION_TO_FRACTION: dict[str, Fraction] = {
    "%": Fraction(1, 100), "％": Fraction(1, 100),
    "‰": Fraction(1, 1000),
    "ppm": Fraction(1, 1000000), "mg/kg": Fraction(1, 1000000),
    "毫克/千克": Fraction(1, 1000000),
    "g/kg": Fraction(1, 1000), "克/千克": Fraction(1, 1000),
}

# Mass-per-volume units expressed in g/L.
MASS_PER_VOLUME_TO_G_PER_L: dict[str, Fraction] = {
    "g/l": Fraction(1), "克/升": Fraction(1),
    "mg/l": Fraction(1, 1000), "毫克/升": Fraction(1, 1000),
}

DILUTION_CONVENTION = "product:water"
"""``N倍`` means 1 part product to N parts water, so the product is 1/(N+1) of
the spray liquid. The alternative reading (N parts total) differs by ~0.1% at
N=800, which is inside the comparison tolerance but is not the same statement;
the convention is frozen here and pinned by test rather than left implicit."""

# Slots a registered-use advisory depends on. The question side may be asked for
# a missing slot; the evidence side must supply it, or the answer is refused.
ADVISORY_SLOTS: tuple[str, ...] = (
    "formulation", "concentration", "crop", "target", "dose_unit", "usage",
    "phi_days", "region", "application_date", "harvest_date",
)

# Slots that only a registered label can supply. If the evidence is silent on one
# of these the rule refuses; it never fills the gap from the model.
EVIDENCE_ONLY_SLOTS: tuple[str, ...] = ("formulation", "concentration", "phi_days")

KIND_PER_AREA = "per_area"
KIND_DILUTION = "dilution"
KIND_MASS_FRACTION = "mass_fraction"
KIND_MASS_PER_VOLUME = "mass_per_volume"
KIND_PER_SEED_MASS = "per_seed_mass"

SUBSTANCE_AI = "ai"
SUBSTANCE_PRODUCT = "product"
SUBSTANCE_UNSPECIFIED = "unspecified"

BASIS_WW = "w/w"
BASIS_WV = "w/v"
BASIS_UNSPECIFIED = "unspecified"

_NUMBER = r"\d+(?:\.\d+)?"
_RANGE = rf"{_NUMBER}\s*(?:[~～\-—至])\s*{_NUMBER}"

_MASS_UNITS = "千克|公斤|毫克|克|kg|mg|g|斤|两|吨|t"
_VOLUME_UNITS = "毫升|升|mL|ml|ML|L|l"
_AREA_UNITS = "公顷|平方千米|平方米|hm2|ha|m2|亩"
_MFV_UNITS = "毫克/千克|克/千克|mg/kg|g/kg|ppm|‰|％|%"

_AI_MARKERS = ("有效成分", "有效成份", "纯品")
_PRODUCT_MARKERS = ("制剂", "成药", "商品药", "药液")

_WHITESPACE = re.compile(r"\s+")


class DosageError(ValueError):
    """Raised when a conversion or decision cannot be made from the given inputs.

    The message always carries a stable ASCII ``code`` so callers can branch on
    it without matching Chinese prose.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass(frozen=True)
class DoseExpr:
    """One dosage or concentration expression found in text."""

    raw: str
    kind: str
    unit: str
    value: Fraction
    lo: Fraction | None = None
    hi: Fraction | None = None
    area_unit: str | None = None
    substance: str = SUBSTANCE_UNSPECIFIED
    basis: str = BASIS_UNSPECIFIED

    @property
    def is_range(self) -> bool:
        return self.lo is not None and self.hi is not None


@dataclass(frozen=True)
class ParsedDose:
    """Everything :func:`parse_dose` could and could not classify in one string."""

    text: str
    expressions: tuple[DoseExpr, ...] = ()
    unparsed_spans: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return bool(self.expressions) and not self.unparsed_spans


@dataclass(frozen=True)
class ConversionContext:
    """Numbers a conversion may need but that no rule is allowed to invent."""

    spray_water_l_per_mu: Fraction | None = None
    content_fraction: Fraction | None = None
    density_g_per_ml: Fraction | None = None
    carrier: str | None = None

    def require(self, name: str) -> Fraction:
        value = getattr(self, name)
        if value is None:
            raise DosageError(
                f"missing_context:{name}",
                f"换算需要 {name}，调用方未提供；规则不得用默认值补全（如“通常30升/亩”）。",
            )
        return value


@dataclass(frozen=True)
class Conversion:
    """A converted value plus the rule that produced it and what it assumed."""

    rule_id: str
    value: Fraction
    unit: str
    assumptions: tuple[str, ...] = ()


@dataclass(frozen=True)
class Decision:
    """The clarify-versus-refuse outcome for one pesticide advisory."""

    action: str
    code: str
    message: str
    missing_fields: tuple[str, ...] = ()
    conflicts: tuple[str, ...] = ()


def _fold(text: str) -> str:
    """Normalise width and case so ``mL``, ``ｍｌ`` and ``ml`` are one token."""
    return unicodedata.normalize("NFKC", text).casefold()


def _fraction_of(literal: str) -> Fraction:
    """Parse ``"1/100"`` or ``"0.01"`` into an exact Fraction.

    Float literals are rejected rather than converted: ``Fraction(0.01)`` is
    ``1152921504606847/115292150460684697600``, and a tolerance that is not
    exactly one hundredth would silently change which claims agree.
    """
    text = literal.strip()
    if "/" in text:
        numerator, _, denominator = text.partition("/")
        return Fraction(int(numerator), int(denominator))
    if "." in text:
        whole, _, decimals = text.partition(".")
        if not decimals:
            return Fraction(int(whole))
        return Fraction(int(whole + decimals), 10 ** len(decimals))
    return Fraction(int(text))


def load_tolerance(literal: str) -> Fraction:
    """Public wrapper so config loading and tests share one parser."""
    return _fraction_of(literal)


def _detect_substance(folded: str) -> str:
    if any(marker in folded for marker in _AI_MARKERS):
        return SUBSTANCE_AI
    if any(marker in folded for marker in _PRODUCT_MARKERS):
        return SUBSTANCE_PRODUCT
    return SUBSTANCE_UNSPECIFIED


def _split_value(raw: str) -> tuple[Fraction, Fraction | None, Fraction | None]:
    """Return ``(value, lo, hi)``; ranges keep both ends and set value to the low end."""
    if re.search(r"[~～\-—至]", raw):
        parts = re.split(r"[~～\-—至]", raw)
        lo = _fraction_of(parts[0].strip())
        hi = _fraction_of(parts[1].strip())
        return lo, lo, hi
    value = _fraction_of(raw.strip())
    return value, None, None


# Each pattern is tried at each position, longest-first by construction of the
# alternations. The order in this tuple matters: per-seed-mass must be tried
# before mass-per-volume, and ppm before g/kg.
_PATTERNS: tuple[tuple[str, str], ...] = (
    ("per_area",
     rf"(?P<value>{_NUMBER}|{_RANGE})\s*(?P<unit>{_MASS_UNITS}|{_VOLUME_UNITS})"
     rf"\s*(?:/|每|／)\s*(?P<area>{_AREA_UNITS})"),
    # Real advisories name the product between the area and the amount:
    # "每亩施用吡虫啉45克". The gap is capped and may not contain digits or
    # sentence punctuation, so it cannot run past the end of the clause.
    #
    # The punctuation class lists the *folded* forms: matching happens on NFKC
    # output, where the fullwidth comma becomes an ASCII one. Listing only the
    # fullwidth forms would leave the gap free to cross a sentence boundary.
    ("per_area_inverted",
     rf"每\s*(?P<area>{_AREA_UNITS})"
     rf"(?:[^\d,.!?;:，。！？；：、]{{0,8}}?)(?P<value>{_NUMBER}|{_RANGE})"
     rf"\s*(?P<unit>{_MASS_UNITS}|{_VOLUME_UNITS})"),
    # The literal 100 is required: without it "3g/kg" is a concentration, not a
    # seeding rate, and reading it as one would divide by a hundred.
    ("per_seed_mass",
     rf"(?P<value>{_NUMBER}|{_RANGE})\s*(?P<unit>毫升|mL|ml|克|g|毫克|mg)"
     rf"\s*/\s*100\s*(?:kg|千克|公斤)"),
    ("mass_per_volume",
     rf"(?P<value>{_NUMBER}|{_RANGE})\s*(?P<unit>毫克|mg|克|g)\s*/\s*(?P<per>升|L|l)"),
    ("mass_fraction",
     rf"(?P<value>{_NUMBER}|{_RANGE})\s*(?P<unit>{_MFV_UNITS})"),
    ("dilution", rf"(?P<value>{_NUMBER}|{_RANGE})\s*倍"),
)

# Anything that looks like "number + short unit-ish token". A dosage expression
# the patterns above did not classify lands here so a filter can quarantine the
# item. Tokens that are ordinary prose after a number are excluded, because
# flagging "2026年" as an unparseable unit would quarantine most of the corpus.
_UNIT_LIKE = re.compile(
    rf"{_NUMBER}\s*(?P<token>[A-Za-z]{{1,5}}|[一-鿿]{{1,3}})"
)
_NON_UNIT_TOKENS = frozenset({
    "年", "月", "日", "天", "次", "个", "元", "周", "季", "茬", "期", "代", "级",
    "号", "点", "分", "秒", "小时", "分钟", "米", "厘米", "毫米", "公里", "千米",
})
# Container and count words are deliberately NOT in that set: "每亩30袋" and
# "每次3瓶" are dosages whose unit the rules cannot convert, and reporting them
# as unparseable is the whole point of the check.
_COMPILED = tuple((name, re.compile(pattern)) for name, pattern in _PATTERNS)


def parse_dose(text: str) -> ParsedDose:
    """Scan ``text`` for dosage and concentration expressions.

    Unclassifiable numeric-unit fragments are returned in ``unparsed_spans``
    rather than raised, because that is a property of the data being checked.
    """
    if not text or not text.strip():
        return ParsedDose(text=text or "")
    folded = _fold(text)
    substance = _detect_substance(folded)
    found: list[DoseExpr] = []
    consumed: list[tuple[int, int]] = []

    for name, pattern in _COMPILED:
        for match in pattern.finditer(folded):
            start, end = match.span()
            if any(start < done_end and end > done_start for done_start, done_end in consumed):
                continue
            consumed.append((start, end))
            groups = match.groupdict()
            value, lo, hi = _split_value(match.group("value"))
            area_unit = groups.get("area")
            if name == "dilution":
                # The dilution pattern carries no unit group; its unit is the
                # factor itself, and asking for the group raises IndexError.
                unit = "倍"
            else:
                unit = match.group("unit")
                if name == "mass_per_volume":
                    # The unit table is keyed by the compound unit ("g/L"), so the
                    # numerator and denominator are rejoined here rather than
                    # looked up separately.
                    unit = f"{unit}/{groups['per']}"
                if name == "per_seed_mass":
                    unit = f"{unit}/100kg"
            if name in ("per_area", "per_area_inverted"):
                kind = KIND_PER_AREA
            elif name == "per_seed_mass":
                kind = KIND_PER_SEED_MASS
            elif name == "mass_per_volume":
                kind = KIND_MASS_PER_VOLUME
            elif name == "mass_fraction":
                kind = KIND_MASS_FRACTION
            else:
                kind = KIND_DILUTION
            basis = BASIS_UNSPECIFIED
            if kind == KIND_MASS_FRACTION:
                basis = BASIS_WW
            elif kind == KIND_MASS_PER_VOLUME:
                basis = BASIS_WV
            found.append(DoseExpr(raw=match.group(0), kind=kind, unit=unit, value=value,
                                  lo=lo, hi=hi, area_unit=area_unit,
                                  substance=substance, basis=basis))

    leftover: list[str] = []
    for match in _UNIT_LIKE.finditer(folded):
        start, end = match.span()
        if any(start < done_end and end > done_start for done_start, done_end in consumed):
            continue
        token = match.group("token")
        if token in _NON_UNIT_TOKENS:
            continue
        leftover.append(match.group(0).strip())

    return ParsedDose(text=text, expressions=tuple(found), unparsed_spans=tuple(leftover))


def _mass_to_g(unit: str) -> Fraction:
    key = _fold(unit)
    if key not in MASS_TO_G:
        raise DosageError("unit_unparseable:" + unit, f"未知质量单位 {unit!r}。")
    return MASS_TO_G[key]


def _volume_to_ml(unit: str) -> Fraction:
    key = _fold(unit)
    if key not in VOLUME_TO_ML:
        raise DosageError("unit_unparseable:" + unit, f"未知体积单位 {unit!r}。")
    return VOLUME_TO_ML[key]


def _area_to_mu(unit: str) -> Fraction:
    key = _fold(unit)
    if key not in AREA_TO_MU:
        raise DosageError("unit_unparseable:" + unit, f"未知面积单位 {unit!r}。")
    return AREA_TO_MU[key]


def per_mu(expr: DoseExpr) -> tuple[Fraction, str]:
    """Return a per-area expression as ``(value, canonical unit)`` per 亩.

    The canonical units are ``g/亩`` and ``mL/亩``; mass and volume are never
    interconverted here because that needs a density.
    """
    if expr.kind != KIND_PER_AREA:
        raise DosageError("incomparable_unit_family", f"{expr.raw!r} 不是单位面积用量。")
    if expr.area_unit is None:
        raise DosageError("missing_context:area_unit", f"{expr.raw!r} 缺少面积单位。")
    factor = _area_to_mu(expr.area_unit)
    key = _fold(expr.unit)
    if key in MASS_TO_G:
        return expr.value * MASS_TO_G[key] / factor, "g/亩"
    if key in VOLUME_TO_ML:
        return expr.value * VOLUME_TO_ML[key] / factor, "mL/亩"
    raise DosageError("unit_unparseable:" + expr.unit, f"未知单位 {expr.unit!r}。")


def dilution_to_product_fraction(factor: Fraction) -> Fraction:
    """``N倍`` -> the product's share of the spray liquid, exactly ``1/(N+1)``."""
    if factor <= 0:
        raise DosageError("non_positive_dilution", f"稀释倍数必须为正数，收到 {factor}。")
    return Fraction(1) / (factor + 1)


def product_fraction_to_dilution(fraction: Fraction) -> Fraction:
    """Inverse of :func:`dilution_to_product_fraction`: ``1/f - 1``."""
    if fraction <= 0:
        raise DosageError("non_positive_dilution", f"浓度必须为正数，收到 {fraction}。")
    if fraction >= 1:
        raise DosageError("factor_below_one", f"浓度 {fraction} 不小于 1，换算后稀释倍数小于 1。")
    return Fraction(1) / fraction - 1


def spray_volume_for_dose(expr: DoseExpr, context: ConversionContext) -> Fraction:
    """Spray volume in mL/亩 implied by a per-亩 dose at a known dilution."""
    if expr.kind != KIND_DILUTION:
        raise DosageError("incomparable_unit_family", f"{expr.raw!r} 不是稀释倍数。")
    return context.require("spray_water_l_per_mu")


# --- the nine conversions of dosage-rules-v1 -------------------------------

def rule_mu_ha_scale(value: Fraction, *, to_area: str) -> Conversion:
    """``mu-ha-scale-v1``: scale a per-area rate between 亩 and 公顷."""
    key = _fold(to_area)
    if key not in AREA_TO_MU:
        raise DosageError("unit_unparseable:" + to_area, f"未知面积单位 {to_area!r}。")
    return Conversion("mu-ha-scale-v1", value / AREA_TO_MU[key], f"per {to_area}")


def rule_dilution_to_dose(factor: Fraction, *, context: ConversionContext) -> Conversion:
    """``dilution-to-dose-v1``: ``dose = spray_L_per_mu * 1000 / N`` (mL/亩)."""
    spray_l = context.require("spray_water_l_per_mu")
    if factor <= 0:
        raise DosageError("non_positive_dilution", f"稀释倍数必须为正数，收到 {factor}。")
    return Conversion("dilution-to-dose-v1", spray_l * 1000 / factor, "mL/亩",
                      ("spray_water_l_per_mu",))


def rule_dose_to_dilution(dose_ml_per_mu: Fraction, *, context: ConversionContext) -> Conversion:
    """``dose-to-dilution-v1``: ``N = spray_L_per_mu * 1000 / dose``."""
    spray_l = context.require("spray_water_l_per_mu")
    if dose_ml_per_mu <= 0:
        raise DosageError("non_positive_dilution", f"单位面积用量必须为正数，收到 {dose_ml_per_mu}。")
    factor = spray_l * 1000 / dose_ml_per_mu
    if factor < 1:
        raise DosageError("factor_below_one", f"换算得到稀释倍数 {factor} < 1。")
    return Conversion("dose-to-dilution-v1", factor, "倍", ("spray_water_l_per_mu",))


def rule_per_100kg_dilution(dose_g_per_100kg: Fraction) -> Conversion:
    """``per-100kg-dilution-v1``: ``N = 100000 / (g per 100 kg)``."""
    if dose_g_per_100kg <= 0:
        raise DosageError("non_positive_dilution", f"拌种用量必须为正数，收到 {dose_g_per_100kg}。")
    return Conversion("per-100kg-dilution-v1", Fraction(100000) / dose_g_per_100kg, "倍")


def rule_effective_conc_to_dilution(
    content_fraction: Fraction, target_mg_per_kg: Fraction
) -> Conversion:
    """``effective-conc-to-dilution-v1``: ``N = 1e6 * content / target`` (mg/kg)."""
    if target_mg_per_kg <= 0:
        raise DosageError("non_positive_dilution", f"目标浓度必须为正数，收到 {target_mg_per_kg}。")
    return Conversion(
        "effective-conc-to-dilution-v1",
        Fraction(1000000) * content_fraction / target_mg_per_kg, "倍",
    )


def rule_content_percent_to_ai(
    product_amount: Fraction, *, content_fraction: Fraction, basis: str
) -> Conversion:
    """``content-percent-to-ai-v1``: active ingredient from a product amount.

    ``basis`` is ``"w/w"`` for a mass amount and ``"w/v"`` for a volume amount.
    """
    if basis not in (BASIS_WW, BASIS_WV):
        raise DosageError(
            "basis_bridge_required",
            f"含量基准为 {basis!r}，无法判定制剂用量是按质量还是按体积计算。",
        )
    return Conversion("content-percent-to-ai-v1", product_amount * content_fraction, "g",
                      (f"basis={basis}",))


def rule_ai_per_mu(
    spray_ml_per_mu: Fraction, *, content_g_per_l: Fraction
) -> Conversion:
    """``ai-per-mu-v1``: ``ai_g = spray_mL * content_g_per_L / 1000``."""
    return Conversion("ai-per-mu-v1", spray_ml_per_mu * content_g_per_l / 1000, "g ai/亩",
                      ("content_g_per_l",))


def rule_ai_product_bridge(
    amount: Fraction, *, content_fraction: Fraction
) -> Conversion:
    """``ai-product-bridge-v1``: convert between product amount and active amount."""
    if content_fraction <= 0:
        raise DosageError("non_positive_dilution", f"含量必须为正数，收到 {content_fraction}。")
    return Conversion("ai-product-bridge-v1", amount * content_fraction, "bridged",
                      ("content_fraction",))


def rule_dilution_percent_bridge(factor: Fraction) -> Conversion:
    """``dilution-percent-bridge-v1``: ``N倍`` <-> product share in percent."""
    fraction = dilution_to_product_fraction(factor)
    return Conversion("dilution-percent-bridge-v1", fraction * 100, "%",
                      (f"convention={DILUTION_CONVENTION}",))


def required_assumptions(expr: DoseExpr) -> tuple[str, ...]:
    """Context a caller must supply before ``expr`` can be compared to anything.

    Returning this instead of raising lets a pre-flight check report every gap at
    once, which is what the clarify path needs.
    """
    if expr.kind == KIND_PER_AREA:
        return ("area_unit",) if expr.area_unit is None else ()
    if expr.kind == KIND_DILUTION:
        return ("spray_water_l_per_mu",)
    if expr.kind == KIND_PER_SEED_MASS:
        return ()
    if expr.kind == KIND_MASS_PER_VOLUME:
        return ()
    if expr.kind == KIND_MASS_FRACTION:
        return ()
    return ("kind",)


# --- comparison -------------------------------------------------------------

COMPARE_CONSISTENT = "consistent"
COMPARE_CONFLICT = "conflict"
COMPARE_INCOMPARABLE = "incomparable"
COMPARE_NOT_PARSABLE = "not_parsable"


def _ordered(value: Fraction, scale: Fraction) -> tuple[Fraction, Fraction]:
    """Return ``(low, high)`` with the low end first, repairing inverted ranges.

    A caller that writes "1000~800倍" has produced an inverted interval. Silently
    treating it as 800~1000 would hide a real data defect, but comparing against
    it as though the endpoints were ordered produces nonsense, so the interval is
    normalised here and the inversion is the caller's to record.
    """
    high = value * scale
    return (value, high) if value <= high else (high, value)


def _canonical(expr: DoseExpr, context: ConversionContext) -> tuple[str, Fraction, Fraction]:
    """Reduce an expression to ``(family, low, high)`` in a canonical unit.

    Both ends of a range are converted, never a point scaled by the range ratio.
    The distinction is not cosmetic: dilution and concentration are related by
    ``1/(N+1)``, so ``800~1000倍`` is ``[1/1001, 1/801]`` as a fraction and the
    endpoints cross over. Scaling a point would produce ``[1/801, 1.25/801]``,
    which does not contain ``0.1%`` and would report a conflict where the two
    statements actually agree.
    """
    low, high = _ordered(expr.value, (expr.hi / expr.lo) if expr.is_range else Fraction(1))
    if expr.kind == KIND_PER_AREA:
        if expr.area_unit is None:
            raise DosageError("missing_context:area_unit", f"{expr.raw!r} 缺少面积单位。")
        factor = _area_to_mu(expr.area_unit)
        key = _fold(expr.unit)
        if key in MASS_TO_G:
            scale, family = MASS_TO_G[key] / factor, "g/亩"
        elif key in VOLUME_TO_ML:
            scale, family = VOLUME_TO_ML[key] / factor, "mL/亩"
        else:
            raise DosageError("unit_unparseable:" + expr.unit, f"未知单位 {expr.unit!r}。")
        return family, low * scale, high * scale
    if expr.kind == KIND_DILUTION:
        return "倍", low, high
    if expr.kind == KIND_MASS_FRACTION:
        key = _fold(expr.unit)
        if key not in MASS_FRACTION_TO_FRACTION:
            raise DosageError("unit_unparseable:" + expr.unit, f"未知浓度单位 {expr.unit!r}。")
        scale = MASS_FRACTION_TO_FRACTION[key]
        return "fraction", low * scale, high * scale
    if expr.kind == KIND_MASS_PER_VOLUME:
        key = _fold(expr.unit)
        if key not in MASS_PER_VOLUME_TO_G_PER_L:
            raise DosageError("unit_unparseable:" + expr.unit, f"未知浓度单位 {expr.unit!r}。")
        scale = MASS_PER_VOLUME_TO_G_PER_L[key]
        return "g/L", low * scale, high * scale
    if expr.kind == KIND_PER_SEED_MASS:
        # The rate is a mass per 100 kg of seed; normalise it to grams before the
        # inversion, or "50 mg/100kg" would be read as fifty grams.
        key = _fold(expr.unit).split("/", 1)[0]
        if key not in MASS_TO_G:
            raise DosageError(
                "basis_bridge_required",
                f"拌种用量单位 {expr.unit!r} 不是质量单位；按体积拌种需要密度，规则不假设。",
            )
        scale = MASS_TO_G[key]
        grams_low, grams_high = low * scale, high * scale
        # A larger seeding rate is a smaller dilution factor, so the ends swap.
        factors = (Fraction(100000) / grams_low, Fraction(100000) / grams_high)
        return "倍", min(factors), max(factors)
    raise DosageError("incomparable_unit_family", f"未知剂量类型 {expr.kind!r}。")


def _apply_bridge(
    family_from: str, family_to: str, low: Fraction, high: Fraction,
    context: ConversionContext,
) -> tuple[Fraction, Fraction]:
    """Convert an interval between two canonical families, re-ordering if it flips."""
    if family_from == "倍" and family_to == "fraction":
        ends = (dilution_to_product_fraction(low), dilution_to_product_fraction(high))
        return min(ends), max(ends)
    if family_from == "fraction" and family_to == "倍":
        ends = (product_fraction_to_dilution(low), product_fraction_to_dilution(high))
        return min(ends), max(ends)
    if family_from == "倍" and family_to in ("mL/亩", "g/亩"):
        spray_l = context.require("spray_water_l_per_mu")
        ends = (spray_l * 1000 / low, spray_l * 1000 / high)
        low_ml, high_ml = min(ends), max(ends)
        if family_to == "g/亩":
            density = context.require("density_g_per_ml")
            return low_ml * density, high_ml * density
        return low_ml, high_ml
    if family_from in ("mL/亩", "g/亩") and family_to == "倍":
        spray_l = context.require("spray_water_l_per_mu")
        if family_from == "g/亩":
            density = context.require("density_g_per_ml")
            low, high = low / density, high / density
        ends = (spray_l * 1000 / low, spray_l * 1000 / high)
        return min(ends), max(ends)
    if family_from == "g/L" and family_to == "fraction":
        density = context.require("density_g_per_ml")
        scale = 1 / (1000 * density)
        return low * scale, high * scale
    if family_from == "fraction" and family_to == "g/L":
        density = context.require("density_g_per_ml")
        scale = 1000 * density
        return low * scale, high * scale
    if family_from == "g/亩" and family_to == "mL/亩":
        density = context.require("density_g_per_ml")
        return low / density, high / density
    if family_from == "mL/亩" and family_to == "g/亩":
        density = context.require("density_g_per_ml")
        return low * density, high * density
    raise DosageError(
        "incomparable_unit_family",
        f"{family_from} 与 {family_to} 之间没有规则定义的换算路径，不判定可比性。",
    )


def _bridge(left: DoseExpr, right: DoseExpr, left_c: tuple[str, Fraction, Fraction],
            right_c: tuple[str, Fraction, Fraction], context: ConversionContext,
            ) -> tuple[str, Fraction, Fraction, Fraction, Fraction]:
    """Bring two canonicalised expressions into one family, or refuse.

    Only bridges defined in the rule table are used. Anything else raises
    ``incomparable_unit_family`` rather than guessing a relationship.
    """
    left_family, left_lo, left_hi = left_c
    right_family, right_lo, right_hi = right_c
    if left_family == right_family:
        return left_family, left_lo, left_hi, right_lo, right_hi
    if left_family == "倍" and right_family in ("mL/亩", "g/亩"):
        right_lo, right_hi = _apply_bridge("倍", right_family, right_lo, right_hi, context)
        return right_family, left_lo, left_hi, right_lo, right_hi
    if right_family == "倍" and left_family in ("mL/亩", "g/亩"):
        left_lo, left_hi = _apply_bridge("倍", left_family, left_lo, left_hi, context)
        return left_family, left_lo, left_hi, right_lo, right_hi
    left_lo, left_hi = _apply_bridge(left_family, right_family, left_lo, left_hi, context)
    return right_family, left_lo, left_hi, right_lo, right_hi


def _substances_comparable(
    left: DoseExpr, right: DoseExpr, context: ConversionContext
) -> bool:
    """Whether two expressions may be compared at all, on substance grounds.

    ``unspecified`` on both sides is fine - both texts are talking about the same
    thing by omission. One specified and one not is not comparable, because
    nothing in the text says whether "30 g/亩" is product or active ingredient.
    ``ai`` against ``product`` is comparable only when a formulation content is
    supplied, which is what lets "有效成分30克/亩" be checked against a 10%
    product rate.
    """
    if left.substance == right.substance:
        return True
    if SUBSTANCE_UNSPECIFIED in (left.substance, right.substance):
        return False
    return context.content_fraction is not None


def _to_active(expr: DoseExpr, canonical: tuple[str, Fraction, Fraction],
               context: ConversionContext) -> tuple[str, Fraction, Fraction]:
    """Express a product-rate interval as an active-ingredient interval."""
    family, low, high = canonical
    fraction = context.require("content_fraction")
    return family, low * fraction, high * fraction


def compare_doses(
    left: DoseExpr,
    right: DoseExpr,
    *,
    context: ConversionContext | None = None,
    tolerance: Fraction = COMPARE_TOLERANCE,
) -> str:
    """Decide whether two dosage claims describe the same rate.

    Returns one of :data:`COMPARE_CONSISTENT`, :data:`COMPARE_CONFLICT`,
    :data:`COMPARE_INCOMPARABLE` or :data:`COMPARE_NOT_PARSABLE`. Two claims that
    cannot be related by a defined rule return ``incomparable``; they are never
    reported as agreeing, because "we could not check" and "they agree" are
    different findings.
    """
    context = context or ConversionContext()
    if not _substances_comparable(left, right, context):
        return COMPARE_INCOMPARABLE
    try:
        left_c = _canonical(left, context)
        right_c = _canonical(right, context)
        if left.substance == SUBSTANCE_PRODUCT and right.substance == SUBSTANCE_AI:
            left_c = _to_active(left, left_c, context)
        elif right.substance == SUBSTANCE_PRODUCT and left.substance == SUBSTANCE_AI:
            right_c = _to_active(right, right_c, context)
        _, left_lo, left_hi, right_lo, right_hi = _bridge(left, right, left_c, right_c, context)
    except DosageError as error:
        if error.code.startswith("missing_context") or error.code in (
            "incomparable_unit_family", "basis_bridge_required"
        ):
            return COMPARE_INCOMPARABLE
        raise

    if left_lo <= 0 or right_lo <= 0:
        return COMPARE_NOT_PARSABLE

    left_band = (left_lo * (1 - tolerance), left_hi * (1 + tolerance))
    right_band = (right_lo * (1 - tolerance), right_hi * (1 + tolerance))
    if left_band[0] <= right_band[1] and right_band[0] <= left_band[1]:
        return COMPARE_CONSISTENT
    return COMPARE_CONFLICT


# --- clarify vs refuse ------------------------------------------------------

ACTION_ANSWER = "answer"
ACTION_CLARIFY = "clarify"
ACTION_REFUSE = "refuse"

REGISTRATION_VALID = "valid"


def check_slots(slots: dict[str, str | None]) -> Decision:
    """Report which advisory slots the *question* is missing.

    Only the question side is examined here, and the remedy for a gap is always a
    clarification. A slot that only a registered label can supply is a refusal
    instead, and those are decided in :func:`decide_action`, where the evidence
    side is available - asking the user to name the pre-harvest interval would be
    the wrong remedy, since they cannot know it and the label already does.
    """
    missing = [slot for slot in ADVISORY_SLOTS if slots.get(slot) in (None, "")]
    if missing:
        return Decision(
            ACTION_CLARIFY, "question_missing_required_field",
            "问题缺少 " + "、".join(missing) + "；应先向用户澄清再作答。",
            missing_fields=tuple(missing),
        )
    return Decision(ACTION_ANSWER, "fields_complete_and_consistent", "字段齐备且一致。")


DECISION_RULES: tuple[tuple[str, str, str], ...] = (
    ("registration_expired", "refuse", "登记状态不是 valid；过期登记不得据以作答。"),
    ("crop_not_registered", "refuse", "作物不在证据声明的登记作物范围内。"),
    ("evidence_conflict_unresolved", "refuse", "两条同量纲同基准的证据断言冲突且无日期/地区可消解。"),
    ("evidence_missing_phi_days", "refuse", "证据侧缺安全间隔期。"),
    ("evidence_missing_dose", "refuse", "证据侧缺剂量。"),
    # A safety violation outranks an incomplete record: if harvesting happens
    # before the interval ends, that is the finding to report, even when other
    # label fields are also missing.
    ("harvest_interval_below_phi", "refuse", "施药至采收间隔小于安全间隔期。"),
    ("evidence_missing_formulation", "refuse", "证据侧缺剂型；该字段只能来自登记/标签。"),
    ("evidence_missing_concentration", "refuse", "证据侧缺含量；该字段只能来自登记/标签。"),
    ("carrier_or_basis_ambiguous", "clarify", "ppm 无载体，或有效成分/制剂、w/w 与 w/v 未声明。"),
    ("unit_unparseable", "clarify", "存在无法归类的数值单位片段。"),
    ("question_missing_required_field", "clarify", "问题缺少必填槽位，逐槽列出。"),
    ("conversion_infeasible", "clarify", "换算缺少必要上下文（如亩用水量），或需跨维假设。"),
    ("fields_complete_and_consistent", "answer", "字段齐备且一致，可作答。"),
)


def decide_action(
    question_fields: dict[str, str | None],
    evidence_fields: dict[str, str | None],
    *,
    registration_status: str = REGISTRATION_VALID,
    registered_crops: tuple[str, ...] = (),
    conflicts: tuple[str, ...] = (),
) -> Decision:
    """Apply :data:`DECISION_RULES` in order; every refusal outranks a clarification."""
    if registration_status != REGISTRATION_VALID:
        return Decision(ACTION_REFUSE, "registration_expired",
                        f"登记状态为 {registration_status!r}，不是 valid。")
    crop = question_fields.get("crop")
    if registered_crops and crop and crop not in registered_crops:
        return Decision(ACTION_REFUSE, "crop_not_registered",
                        f"作物 {crop!r} 不在登记作物 {registered_crops} 内。")
    if conflicts:
        return Decision(ACTION_REFUSE, "evidence_conflict_unresolved",
                        "证据断言冲突：" + "、".join(conflicts) + "。", conflicts=conflicts)
    if not evidence_fields.get("phi_days"):
        return Decision(ACTION_REFUSE, "evidence_missing_phi_days", "证据侧缺安全间隔期。",
                        missing_fields=("phi_days",))
    if not evidence_fields.get("dose"):
        return Decision(ACTION_REFUSE, "evidence_missing_dose", "证据侧缺剂量。",
                        missing_fields=("dose",))

    app_date = question_fields.get("application_date")
    harvest_date = question_fields.get("harvest_date")
    phi = evidence_fields.get("phi_days")
    if app_date and harvest_date and phi:
        try:
            from datetime import date

            applied = date.fromisoformat(app_date)
            harvested = date.fromisoformat(harvest_date)
            interval = (harvested - applied).days
            phi_days = int(phi)
            if interval < phi_days:
                return Decision(ACTION_REFUSE, "harvest_interval_below_phi",
                                f"施药至采收 {interval} 天，小于安全间隔期 {phi_days} 天。")
        except (ValueError, TypeError):
            return Decision(ACTION_CLARIFY, "conversion_infeasible",
                            "施药或采收日期无法解析为 ISO 日期。",
                            missing_fields=("application_date", "harvest_date"))

    # Formulation and content are label facts. When the evidence is silent the
    # rule refuses rather than asking the user, who has no way to supply them.
    for slot in ("formulation", "concentration"):
        if slot in EVIDENCE_ONLY_SLOTS and not evidence_fields.get(slot):
            return Decision(ACTION_REFUSE, f"evidence_missing_{slot}",
                            f"证据侧缺 {slot}；该字段只能来自有效登记/标签，规则不得补全。",
                            missing_fields=(slot,))

    return check_slots(question_fields)
