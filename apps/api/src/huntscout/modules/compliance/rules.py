"""Rules a kind of product may fall under, taken from regulators' own pages.

Every rule here was written from a page of the regulator that was read on the date the rule
carries. What a rule says is required is what that page says, and nothing more: where the page
gave the scope and not the duty, the rule says so. Pages that could not be read have no rule;
they are listed as gaps, so that silence is never taken for clearance.

How a product is matched is this module's own judgement, not the regulator's: words in the
product's name and category. Words catch products wrongly and miss others. A match is a prompt
to read the page, and no match clears nothing.

A rule set is never changed once results rest on it. A change is a new version.

Pure: no database, no network.
"""

import re
from dataclasses import dataclass
from datetime import date
from functools import cache
from typing import Literal

Where = Literal["name", "category"]

_READ = date(2026, 12, 23)
_READ_LATER = date(2026, 12, 24)
_CPSC = "U.S. Consumer Product Safety Commission"
_FDA = "U.S. Food and Drug Administration"
_EPA = "U.S. Environmental Protection Agency"
_FTC = "U.S. Federal Trade Commission"


@dataclass(frozen=True)
class Clause:
    """One way a rule is matched: any of the words, and where given one of `also` as well."""

    words: tuple[str, ...]
    also: tuple[str, ...] = ()


@dataclass(frozen=True)
class Rule:
    key: str
    # The kind of product, in the plural: "Children's products".
    label: str

    @property
    def named(self) -> str:
        """The label as it reads inside a sentence: "children's products"."""
        return self.label[0].lower() + self.label[1:]

    regulator: str
    source_title: str
    source_url: str
    read_on: date
    # What the page says the rule covers.
    applies_to: str
    # What the page says must be done. Empty when the page gave the scope only.
    requires: tuple[str, ...]
    # The duty in a few words, for a sentence: "need third-party testing and ...".
    gist: str
    note: str
    # True: a product that matches is not ranked unless the mission allows this kind.
    gate: bool
    clauses: tuple[Clause, ...]
    # Phrases that are taken out of the text before it is matched.
    ignore: tuple[str, ...] = ()
    # Phrases that switch the rule off for the product.
    unless: tuple[str, ...] = ()


@dataclass(frozen=True)
class Gap:
    """Something the rule set does not cover, and why."""

    key: str
    label: str
    # The label as it reads inside a sentence.
    named: str
    text: str
    # Words that show a product is concerned. Empty: it concerns every product.
    words: tuple[str, ...] = ()
    ignore: tuple[str, ...] = ()


@dataclass(frozen=True)
class RuleSet:
    version: str
    as_of: date
    rules: tuple[Rule, ...]
    gaps: tuple[Gap, ...]

    def rule(self, key: str) -> Rule:
        return next(rule for rule in self.rules if rule.key == key)

    def gap(self, key: str) -> Gap:
        return next(gap for gap in self.gaps if gap.key == key)

    @property
    def gate_keys(self) -> tuple[str, ...]:
        return tuple(rule.key for rule in self.rules if rule.gate)

    @property
    def standing(self) -> tuple[Gap, ...]:
        """The gaps that concern every product."""
        return tuple(gap for gap in self.gaps if not gap.words)


@dataclass(frozen=True)
class Hit:
    rule: Rule
    # The rule's word that was found, as the rule writes it.
    word: str
    where: Where


@dataclass(frozen=True)
class GapHit:
    gap: Gap
    word: str
    where: Where


@dataclass(frozen=True)
class Matched:
    rules: tuple[Hit, ...]
    gaps: tuple[GapHit, ...]


# --- matching ------------------------------------------------------------------------------

_ES_ENDINGS = ("s", "x", "z", "ch", "sh")


def normal(text: str) -> str:
    """Lower case, letters and digits only, single spaces: "Kids' T-Shirt" -> "kids t shirt"."""
    text = text.casefold().replace("&", " and ").replace("'", "").replace("\u2019", "")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


@cache
def _pattern(phrase: str) -> re.Pattern[str]:
    """The phrase as whole words, with the plain plural of its last word."""
    words = normal(phrase)
    plural = "es" if words.endswith(_ES_ENDINGS) else "s"
    return re.compile(rf"(?<![a-z0-9]){re.escape(words)}(?:{plural})?(?![a-z0-9])")


def _without(text: str, phrases: tuple[str, ...]) -> str:
    for phrase in phrases:
        text = _pattern(phrase).sub(" ", text)
    return text


def _found(
    words: tuple[str, ...], texts: tuple[tuple[Where, str], ...]
) -> tuple[str, Where] | None:
    for where, text in texts:
        for word in words:
            if _pattern(word).search(text):
                return word, where
    return None


def match(title: str, category: str, rule_set: RuleSet) -> Matched:
    """The rules and the gaps a product's name and category point at."""
    name, kind = normal(title), normal(category)
    hits: list[Hit] = []
    for rule in rule_set.rules:
        if _found(rule.unless, (("name", name), ("category", kind))):
            continue
        texts: tuple[tuple[Where, str], ...] = (
            ("name", _without(name, rule.ignore)),
            ("category", _without(kind, rule.ignore)),
        )
        for clause in rule.clauses:
            found = _found(clause.words, texts)
            if found is None or (clause.also and _found(clause.also, texts) is None):
                continue
            hits.append(Hit(rule, found[0], found[1]))
            break
    gaps: list[GapHit] = []
    for gap in rule_set.gaps:
        if not gap.words:
            continue
        found = _found(
            gap.words,
            (("name", _without(name, gap.ignore)), ("category", _without(kind, gap.ignore))),
        )
        if found is not None:
            gaps.append(GapHit(gap, found[0], found[1]))
    return Matched(tuple(hits), tuple(gaps))


# --- version 1 -----------------------------------------------------------------------------

_CLOTHING = (
    "shirt",
    "t shirt",
    "tshirt",
    "hoodie",
    "sweater",
    "sweatshirt",
    "jacket",
    "pants",
    "jeans",
    "leggings",
    "shorts",
    "skirt",
    "dress",
    "sock",
    "underwear",
    "pajama",
    "pyjama",
    "sleepwear",
    "nightgown",
    "robe",
    "bathrobe",
    "scarf",
    "scarves",
)
_CLOTHING_IGNORE = (
    "shirt folder",
    "pants hanger",
    "skirt hanger",
    "jacket hanger",
    "scarf hanger",
    "sock organizer",
    "underwear organizer",
    "dress form",
    "dress shoe",
    "robe hook",
)

RULES_V1 = RuleSet(
    version="v1",
    as_of=_READ_LATER,
    rules=(
        Rule(
            key="childrens_product",
            label="Children's products",
            regulator=_CPSC,
            source_title="Children's Products",
            source_url=(
                "https://www.cpsc.gov/Business--Manufacturing/Business-Education/childrens-products"
            ),
            read_on=_READ,
            applies_to=(
                "A consumer product designed or intended primarily for children 12 years of "
                "age or younger."
            ),
            requires=(
                "Third-party testing.",
                "A written Children's Product Certificate that shows compliance.",
            ),
            gist="need third-party testing and a written Children's Product Certificate",
            note="",
            gate=True,
            clauses=(
                Clause(
                    (
                        "kid",
                        "child",
                        "children",
                        "childrens",
                        "toddler",
                        "baby",
                        "babies",
                        "infant",
                        "newborn",
                        "nursery",
                        "preschool",
                        "boys",
                        "girls",
                        "crib",
                        "stroller",
                        "high chair",
                        "sippy cup",
                        "pacifier",
                        "teether",
                        "toy storage",
                        "toy box",
                        "toy chest",
                        "toy organizer",
                        "toy bin",
                    )
                ),
            ),
            ignore=(
                "baby shower",
                "baby blue",
                "baby pink",
                "babys breath",
                "baby breath",
                "baby carrot",
                "baby spinach",
                "baby back",
                "kid glove",
                "kid leather",
            ),
        ),
        Rule(
            key="toy",
            label="Toys",
            regulator=_CPSC,
            source_title="Toy Safety",
            source_url=(
                "https://www.cpsc.gov/Business--Manufacturing/Business-Education/Toy-Safety"
            ),
            read_on=_READ,
            applies_to=(
                "Any object designed, manufactured, or marketed as a plaything for children "
                "under 14 years of age."
            ),
            requires=(
                "Compliance with the toy safety standard ASTM F963, which 16 CFR part 1250 "
                "makes mandatory.",
                "A Children's Product Certificate.",
                "The tracking label that children's products must carry.",
            ),
            gist=(
                "must meet the toy safety standard ASTM F963 and need a Children's Product "
                "Certificate and a tracking label"
            ),
            note="",
            gate=True,
            clauses=(
                Clause(
                    (
                        "toy",
                        "plaything",
                        "playset",
                        "doll",
                        "dollhouse",
                        "stuffed animal",
                        "action figure",
                        "building block",
                        "play dough",
                        "playdough",
                        "water gun",
                        "squirt gun",
                        "rattle",
                        "fidget spinner",
                    )
                ),
            ),
            ignore=(
                "dog toy",
                "cat toy",
                "pet toy",
                "puppy toy",
                "kitten toy",
                "bird toy",
                "chew toy",
                "toy storage",
                "toy box",
                "toy chest",
                "toy organizer",
                "toy bin",
                "toy poodle",
                "adult toy",
            ),
            unless=("pet supplies", "pet products", "for dogs", "for cats", "for pets"),
        ),
        Rule(
            key="magnets",
            label="Products with small magnets",
            regulator=_CPSC,
            source_title="Magnets",
            source_url="https://www.cpsc.gov/Business--Manufacturing/Business-Guidance/Magnets",
            read_on=_READ,
            applies_to=(
                "Products with loose or separable magnets that are designed, marketed, or "
                "intended to be used for entertainment, jewelry and the other uses the page "
                "lists (16 CFR part 1262)."
            ),
            requires=(
                "Each loose or separable magnet must have a flux index of less than "
                "50 kG\u00b2 mm\u00b2.",
                "A certificate: a Children's Product Certificate or a General Certificate of "
                "Conformity.",
            ),
            gist="may hold only weak loose magnets and need a certificate",
            note="Applies to products manufactured after October 21, 2022.",
            gate=False,
            clauses=(
                Clause(
                    ("magnet", "magnetic"),
                    also=(
                        "toy",
                        "fidget",
                        "puzzle",
                        "sculpture",
                        "ball",
                        "bead",
                        "cube",
                        "tile",
                        "block",
                        "stick",
                        "putty",
                        "stress",
                        "jewelry",
                        "bracelet",
                        "necklace",
                        "earring",
                        "anklet",
                        "kid",
                        "children",
                    ),
                ),
            ),
        ),
        Rule(
            key="cosmetic",
            label="Cosmetics",
            regulator=_FDA,
            source_title="Modernization of Cosmetics Regulation Act of 2022 (MoCRA)",
            source_url=(
                "https://www.fda.gov/cosmetics/cosmetics-laws-regulations/"
                "modernization-cosmetics-regulation-act-2022-mocra"
            ),
            read_on=_READ,
            applies_to=(
                "Cosmetic products. The page gives as examples makeup, nail polishes, shaving "
                "cream, perfumes, face and body cleansers, haircare products, moisturizers and "
                "other skincare products."
            ),
            requires=(
                "The facility is registered with FDA, and the registration renewed every two "
                "years.",
                "A responsible person lists each marketed cosmetic product with FDA, with its "
                "ingredients.",
                "Serious adverse events are reported to FDA within 15 business days.",
                "Records that substantiate the product's safety are kept.",
            ),
            gist=(
                "need a facility registered with FDA, each product listed with its "
                "ingredients, and records that substantiate safety"
            ),
            note="The page says some small businesses are exempt from parts of this, with "
            "exceptions.",
            gate=True,
            clauses=(
                Clause(
                    (
                        "makeup",
                        "lipstick",
                        "lip gloss",
                        "lip balm",
                        "mascara",
                        "eyeliner",
                        "eyeshadow",
                        "eye shadow",
                        "concealer",
                        "nail polish",
                        "shaving cream",
                        "shave cream",
                        "perfume",
                        "cologne",
                        "eau de parfum",
                        "eau de toilette",
                        "cleanser",
                        "face wash",
                        "body wash",
                        "shampoo",
                        "hair conditioner",
                        "leave in conditioner",
                        "deep conditioner",
                        "hair mask",
                        "hair serum",
                        "hair oil",
                        "hair gel",
                        "hairspray",
                        "hair spray",
                        "moisturizer",
                        "moisturiser",
                        "lotion",
                        "face cream",
                        "hand cream",
                        "body butter",
                        "face serum",
                        "serum",
                        "skincare",
                        "skin care",
                    )
                ),
            ),
            ignore=(
                "makeup brush",
                "makeup bag",
                "makeup mirror",
                "makeup organizer",
                "makeup case",
                "makeup sponge",
                "makeup vanity",
                "makeup light",
                "makeup holder",
                "makeup storage",
                "makeup headband",
                "makeup remover cloth",
                "makeup remover pad",
                "makeup remover towel",
                "nail polish organizer",
                "nail polish holder",
                "nail polish rack",
                "perfume atomizer",
                "perfume bottle",
                "shampoo dispenser",
                "shampoo brush",
                "shampoo bottle",
                "lotion dispenser",
                "lotion bottle",
                "lotion pump",
                "skincare fridge",
                "skin care fridge",
                "skincare organizer",
                "skincare headband",
            ),
        ),
        Rule(
            key="medical_device",
            label="Medical devices",
            regulator=_FDA,
            source_title="Overview of Device Regulation",
            source_url=(
                "https://www.fda.gov/medical-devices/"
                "device-advice-comprehensive-regulatory-assistance/overview-device-regulation"
            ),
            read_on=_READ,
            applies_to=(
                "Medical devices. The page lists what applies to a device; it does not say "
                "what makes a product one. FDA's own classification decides that."
            ),
            requires=(
                "Establishment registration with FDA.",
                "Listing of the device with FDA.",
                "A premarket notification, the 510(k), unless the device is exempt: the page "
                "says most Class I devices and some Class II devices are.",
                "Labelling that meets FDA's requirements.",
            ),
            gist=(
                "need an establishment registered with FDA, the device listed, and for many "
                "devices a premarket notification"
            ),
            note="",
            gate=True,
            clauses=(
                Clause(
                    (
                        "medical",
                        "surgical",
                        "blood pressure monitor",
                        "blood pressure cuff",
                        "oximeter",
                        "glucose meter",
                        "glucose monitor",
                        "glucometer",
                        "nebulizer",
                        "hearing aid",
                        "stethoscope",
                        "tens unit",
                        "syringe",
                        "bandage",
                        "first aid",
                        "contact lens",
                        "forehead thermometer",
                        "ear thermometer",
                        "fever thermometer",
                        "basal thermometer",
                        "oral thermometer",
                        "knee brace",
                        "back brace",
                        "wrist brace",
                        "ankle brace",
                        "elbow brace",
                        "posture corrector",
                        "pregnancy test",
                        "ovulation test",
                        "condom",
                        "cpap",
                        "wheelchair",
                        "crutch",
                        "rollator",
                        "denture",
                    )
                ),
            ),
            ignore=(
                "medical grade",
                "medical alert",
                "medical binder",
                "medical organizer",
                "bandage dress",
            ),
        ),
        Rule(
            key="dietary_supplement",
            label="Dietary supplements",
            regulator=_FDA,
            source_title="Dietary Supplements",
            source_url="https://www.fda.gov/food/dietary-supplements",
            read_on=_READ,
            applies_to="Dietary supplements.",
            requires=(
                "The firm evaluates the safety and the labelling of its products before they "
                "are marketed.",
                "A product that is adulterated or misbranded may not be marketed.",
            ),
            gist=(
                "make the firm responsible for the safety and the labelling of each product "
                "before it is marketed"
            ),
            note="",
            gate=True,
            clauses=(
                Clause(
                    (
                        "supplement",
                        "dietary",
                        "vitamin",
                        "multivitamin",
                        "probiotic",
                        "prebiotic",
                        "protein powder",
                        "whey protein",
                        "collagen powder",
                        "collagen peptide",
                        "creatine",
                        "melatonin",
                        "ashwagandha",
                        "fish oil",
                        "omega 3",
                        "softgel",
                        "gummies",
                        "pre workout",
                        "bcaa",
                    )
                ),
            ),
            ignore=(
                "vitamin organizer",
                "vitamin case",
                "vitamin holder",
                "vitamin c serum",
                "vitamin c cream",
                "vitamin e oil",
                "vitamin e cream",
                "supplement organizer",
                "supplement funnel",
                "protein powder container",
            ),
        ),
        Rule(
            key="pesticide",
            label="Pesticides",
            regulator=_EPA,
            source_title="About Pesticide Registration",
            source_url="https://www.epa.gov/pesticide-registration/about-pesticide-registration",
            read_on=_READ,
            applies_to=(
                "Any substance intended for preventing, destroying, repelling or mitigating "
                "any pest."
            ),
            requires=(
                "Every pesticide sold or distributed in the United States, imported ones "
                "included, is registered by EPA.",
                "The label is approved as part of the registration.",
            ),
            gist=(
                "must be registered by EPA to be sold in the United States, with a label "
                "approved as part of the registration"
            ),
            note="",
            gate=True,
            clauses=(
                Clause(
                    (
                        "pesticide",
                        "insecticide",
                        "herbicide",
                        "fungicide",
                        "rodenticide",
                        "miticide",
                        "weed killer",
                        "ant killer",
                        "roach killer",
                        "bug killer",
                        "insect killer",
                        "wasp killer",
                        "flea killer",
                        "bug spray",
                        "repellent",
                        "repellant",
                        "flea and tick",
                        "flea treatment",
                        "rat poison",
                        "mouse poison",
                        "ant bait",
                        "roach bait",
                        "rat bait",
                        "mouse bait",
                        "mothball",
                        "moth ball",
                    )
                ),
            ),
            ignore=(
                "water repellent",
                "water repellant",
                "stain repellent",
                "oil repellent",
                "dust repellent",
                "ultrasonic repellent",
                "ultrasonic pest repellent",
                "electronic repellent",
            ),
        ),
        Rule(
            key="pesticide_device",
            label="Pest-control devices",
            regulator=_EPA,
            source_title="Pesticide Devices: A Guide for Consumers",
            source_url="https://www.epa.gov/pesticides/pesticide-devices-guide-consumers",
            read_on=_READ,
            applies_to=(
                "Devices that work against pests. The page names ultraviolet light units, air "
                "purifiers and filters that make pesticidal claims, water purifiers, "
                "ultrasonic and electromagnetic repellers and bug zappers."
            ),
            requires=(
                "The device is produced in an establishment registered with EPA.",
                "The device carries directions for use.",
                "No false or misleading claims are made for it.",
            ),
            gist=(
                "must be made in an establishment registered with EPA and carry directions for use"
            ),
            note="The page says some states require devices to be registered as well.",
            gate=True,
            clauses=(
                Clause(
                    (
                        "bug zapper",
                        "mosquito zapper",
                        "fly zapper",
                        "insect zapper",
                        "ultrasonic pest",
                        "ultrasonic repeller",
                        "ultrasonic repellent",
                        "pest repeller",
                        "rodent repeller",
                        "mouse repeller",
                        "mosquito repeller",
                        "electromagnetic repeller",
                        "uv sanitizer",
                        "uv sterilizer",
                        "uv light sanitizer",
                        "uv wand",
                        "uvc",
                        "germicidal lamp",
                        "water purifier",
                    )
                ),
                Clause(
                    ("air purifier", "air filter", "water filter"),
                    also=(
                        "germ",
                        "bacteria",
                        "virus",
                        "viruses",
                        "mold",
                        "mould",
                        "antibacterial",
                        "antimicrobial",
                        "sanitizing",
                        "sterilizing",
                        "kills",
                        "uv",
                    ),
                ),
            ),
        ),
        Rule(
            key="germ_claim",
            label="Products that claim to control germs",
            regulator=_EPA,
            source_title="Consumer Products Treated with Pesticides",
            source_url="https://www.epa.gov/safepestcontrol/consumer-products-treated-pesticides",
            read_on=_READ_LATER,
            applies_to=(
                "Products treated with a pesticide, and what may be claimed for them. The page "
                "gives as public health claims: fights germs, provides antibacterial "
                "protection, or controls fungus."
            ),
            requires=(
                "A treated product that is not registered by EPA must not make public health "
                "claims.",
                "A product that claims to be effective in controlling microorganisms must be "
                "registered as a pesticide.",
                "The exemption for treated articles covers the protection of the product "
                "itself only, and only where the pesticide is registered for that use.",
            ),
            gist=(
                "must be registered as pesticides by EPA, unless the claim is only that the "
                "product itself is protected"
            ),
            note=(
                "The match is on a word in the name that reads as such a claim. Whether a "
                "product is treated at all is not known from its name."
            ),
            gate=True,
            clauses=(
                Clause(
                    (
                        "antibacterial",
                        "anti bacterial",
                        "antimicrobial",
                        "anti microbial",
                        "antifungal",
                        "anti fungal",
                        "antiviral",
                        "germ",
                        "germicidal",
                        "disinfectant",
                        "disinfecting",
                        "disinfect",
                        "kills bacteria",
                        "kills viruses",
                    )
                ),
            ),
            ignore=("wheat germ",),
        ),
        Rule(
            key="textile_label",
            label="Clothing and household textiles",
            regulator=_FTC,
            source_title="Threading Your Way Through the Labeling Requirements Under the "
            "Textile and Wool Acts",
            source_url=(
                "https://www.ftc.gov/business-guidance/resources/"
                "threading-your-way-through-labeling-requirements-under-textile-wool-acts"
            ),
            read_on=_READ,
            applies_to="Most clothing and textile products commonly used in a household.",
            requires=(
                "A label that gives the fiber content, the country of origin and the identity "
                "of the manufacturer or of another business responsible for the product.",
            ),
            gist=(
                "need a label with the fiber content, the country of origin and the business "
                "responsible"
            ),
            note="",
            gate=False,
            clauses=(
                Clause(
                    (
                        *_CLOTHING,
                        "towel",
                        "washcloth",
                        "blanket",
                        "bed sheet",
                        "sheet set",
                        "pillowcase",
                        "pillow cover",
                        "duvet cover",
                        "comforter",
                        "quilt",
                        "bedding",
                        "bedspread",
                        "curtain",
                        "drape",
                        "tablecloth",
                        "cloth napkin",
                        "apron",
                        "dish cloth",
                    )
                ),
            ),
            ignore=(
                *_CLOTHING_IGNORE,
                "paper towel",
                "towel rack",
                "towel bar",
                "towel holder",
                "towel hook",
                "towel ring",
                "towel warmer",
                "blanket ladder",
                "blanket basket",
                "shower curtain",
                "curtain rod",
                "curtain ring",
                "curtain hook",
                "curtain tieback",
                "curtain light",
                "apron hook",
            ),
        ),
        Rule(
            key="food_contact",
            label="Things that touch food",
            regulator=_FDA,
            source_title="Food Ingredients & Packaging",
            source_url="https://www.fda.gov/food/food-ingredients-packaging",
            read_on=_READ,
            applies_to=(
                "Substances that come into contact with food, such as those added to "
                "packaging materials, cookware or containers. The page says FDA regulates "
                "their safety."
            ),
            requires=(),
            gist="are within what FDA regulates; the page read does not say what a seller must do",
            note=(
                "The page that was read gives the scope only. What a seller must do or show "
                "was not on it."
            ),
            gate=False,
            clauses=(
                Clause(
                    (
                        "cookware",
                        "bakeware",
                        "dinnerware",
                        "drinkware",
                        "flatware",
                        "silverware",
                        "cutlery",
                        "utensil",
                        "food grade",
                        "food storage",
                        "food container",
                        "lunch box",
                        "bento",
                        "frying pan",
                        "saucepan",
                        "skillet",
                        "wok",
                        "griddle",
                        "stock pot",
                        "stockpot",
                        "cooking pot",
                        "dutch oven",
                        "pressure cooker",
                        "slow cooker",
                        "air fryer",
                        "kettle",
                        "teapot",
                        "tea infuser",
                        "infuser",
                        "coffee maker",
                        "french press",
                        "coffee grinder",
                        "blender",
                        "juicer",
                        "spatula",
                        "whisk",
                        "ladle",
                        "tongs",
                        "spoon",
                        "chopsticks",
                        "cutting board",
                        "chopping board",
                        "kitchen knife",
                        "chef knife",
                        "chefs knife",
                        "paring knife",
                        "bread knife",
                        "steak knife",
                        "steak knives",
                        "knife set",
                        "garlic press",
                        "salt mill",
                        "pepper mill",
                        "pepper grinder",
                        "salt grinder",
                        "grater",
                        "peeler",
                        "colander",
                        "strainer",
                        "mixing bowl",
                        "salad bowl",
                        "serving bowl",
                        "cereal bowl",
                        "soup bowl",
                        "dinner plate",
                        "serving platter",
                        "mug",
                        "tumbler",
                        "water bottle",
                        "baby bottle",
                        "sippy cup",
                        "drinking glass",
                        "wine glass",
                        "measuring cup",
                        "straw",
                        "ice cube tray",
                        "ice tray",
                        "baking sheet",
                        "baking pan",
                        "baking mat",
                        "baking dish",
                        "muffin pan",
                        "cake pan",
                        "loaf pan",
                        "cookie cutter",
                        "rolling pin",
                        "mason jar",
                        "spice jar",
                        "thermos",
                        "canister",
                    )
                ),
            ),
            ignore=(
                "mug rack",
                "mug tree",
                "mug holder",
                "utensil holder",
                "utensil organizer",
                "utensil crock",
                "spoon rest",
                "knife block",
                "knife sharpener",
                "water bottle holder",
                "water bottle cage",
                "water bottle brush",
                "straw brush",
                "spice jar label",
                "straw hat",
                "straw basket",
                "straw bag",
                "makeup blender",
                "beauty blender",
                "sink strainer",
                "drain strainer",
            ),
        ),
    ),
    gaps=(
        Gap(
            key="powered",
            label="Batteries, mains power and radio",
            named="batteries, mains power and radio",
            text=(
                "The pages on radio equipment (Federal Communications Commission), on lithium "
                "batteries in transport (Pipeline and Hazardous Materials Safety "
                "Administration) and on button and coin cells (Consumer Product Safety "
                "Commission) refused to be read on 2026-12-23. This rule set has no rule for "
                "products with a battery, a plug or a radio."
            ),
            words=(
                "battery",
                "batteries",
                "rechargeable",
                "lithium",
                "usb",
                "charger",
                "charging",
                "cordless",
                "electric",
                "electrical",
                "electronic",
                "bluetooth",
                "wireless",
                "wifi",
                "wi fi",
                "plug in",
                "power bank",
                "power strip",
                "extension cord",
                "led",
                "button cell",
                "coin cell",
                "remote control",
                "lamp",
                "flashlight",
                "headphone",
                "earbud",
                "speaker",
                "air purifier",
                "humidifier",
                "heater",
                "hair dryer",
                "vacuum cleaner",
                "air fryer",
                "coffee maker",
                "blender",
                "toaster",
                "massager",
                "drone",
                "smart watch",
                "smartwatch",
            ),
            ignore=(
                "non electric",
                "no battery",
                "no batteries",
                "battery free",
                "battery organizer",
                "battery storage",
                "wireless bra",
                "lamp shade",
                "oil lamp",
                "speaker stand",
                "blender bottle",
                "makeup blender",
                "beauty blender",
            ),
        ),
        Gap(
            key="clothing_flammability",
            label="Flammability of clothing",
            named="the flammability of clothing",
            text=(
                "The Consumer Product Safety Commission's page on the flammability of "
                "clothing textiles refused to be read on 2026-12-23. This rule set has no "
                "rule for it."
            ),
            words=(*_CLOTHING, "costume"),
            ignore=_CLOTHING_IGNORE,
        ),
        Gap(
            key="prop65",
            label="California Proposition 65",
            named="California Proposition 65",
            text=(
                "California's pages on Proposition 65 warnings returned nothing that could be "
                "read on 2026-12-23. This rule set has no rule for it, for any product."
            ),
        ),
        Gap(
            key="amazon_policy",
            label="Amazon's own rules",
            named="Amazon's own rules",
            text=(
                "Amazon's restricted products, the categories that need its approval and its "
                "dangerous goods classification are not checked. This tool does not read "
                "Amazon's pages."
            ),
        ),
        Gap(
            key="ip",
            label="Patents and trade marks",
            named="patents or trade marks",
            text="No check of patents, design rights or trade marks is made.",
        ),
    ),
)

RULE_SETS = {RULES_V1.version: RULES_V1}
CURRENT = RULES_V1
