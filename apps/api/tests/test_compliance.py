"""Product rules: the rule set, how a product is matched, and what a match does to a result.

The words a rule is matched by are this tool's judgement. These tests pin the cases that were
thought about, so that a change to a word list shows up as a change in a test.
"""

import csv
import io
from urllib.parse import urlsplit

import pytest

from huntscout.modules.compliance import rules
from huntscout.modules.compliance.rules import CURRENT, match, normal

from .test_opportunities import (
    HEADER,
    KITCHEN,
    add_tables,
    by_asin,
    doubts,
    finished,
    levers,
    load,
    metric,
    opportunities,
    opportunity,
    team,  # noqa: F401
)
from .test_research import API, mission

REGULATORS = {
    "U.S. Consumer Product Safety Commission": "www.cpsc.gov",
    "U.S. Food and Drug Administration": "www.fda.gov",
    "U.S. Environmental Protection Agency": "www.epa.gov",
    "U.S. Federal Trade Commission": "www.ftc.gov",
}
GATED = (
    "childrens_product",
    "toy",
    "cosmetic",
    "medical_device",
    "dietary_supplement",
    "pesticide",
    "pesticide_device",
    "germ_claim",
)


# --- the rule set ---------------------------------------------------------------------------


def test_every_rule_names_the_regulators_page_it_was_written_from():
    assert CURRENT.version == "v1" and rules.RULE_SETS == {"v1": CURRENT}
    keys = [rule.key for rule in CURRENT.rules]
    assert len(keys) == len(set(keys)) == 11
    for rule in CURRENT.rules:
        url = urlsplit(rule.source_url)
        assert url.scheme == "https" and url.netloc == REGULATORS[rule.regulator], rule.key
        assert rule.read_on <= CURRENT.as_of
        assert rule.label and rule.source_title and rule.applies_to and rule.gist
        assert rule.named[0].islower() and rule.named[1:] == rule.label[1:]
        assert rule.clauses and all(clause.words for clause in rule.clauses)


def test_only_a_rule_whose_page_states_a_duty_can_keep_a_result_out_of_the_order():
    assert CURRENT.gate_keys == GATED
    for rule in CURRENT.rules:
        if rule.gate:
            assert rule.requires, rule.key
        if not rule.requires:
            # The page gave the scope only, and the rule says so instead of filling it in.
            assert not rule.gate and "scope only" in rule.note, rule.key
    assert [rule.key for rule in CURRENT.rules if not rule.requires] == ["food_contact"]


def test_what_could_not_be_read_is_listed_as_a_gap_and_never_as_a_rule():
    assert [gap.key for gap in CURRENT.gaps] == [
        "powered",
        "clothing_flammability",
        "prop65",
        "amazon_policy",
        "ip",
    ]
    # Three concern every product; two are shown by words in a product's name.
    assert [gap.key for gap in CURRENT.standing] == ["prop65", "amazon_policy", "ip"]
    assert all(gap.label and gap.named and gap.text for gap in CURRENT.gaps)
    for key in ("powered", "clothing_flammability", "prop65"):
        assert "2026-12-23" in CURRENT.gap(key).text


def test_the_words_of_a_rule_are_written_the_way_text_is_compared():
    for rule in CURRENT.rules:
        listed = [word for clause in rule.clauses for word in (*clause.words, *clause.also)]
        for word in (*listed, *rule.ignore, *rule.unless):
            assert normal(word) == word, (rule.key, word)
        for clause in rule.clauses:
            assert len(clause.words) == len(set(clause.words)), rule.key
    for gap in CURRENT.gaps:
        for word in (*gap.words, *gap.ignore):
            assert normal(word) == word, (gap.key, word)


# --- matching -------------------------------------------------------------------------------


def found(title, category=""):
    matched = match(title, category, CURRENT)
    return [hit.rule.key for hit in matched.rules], [hit.gap.key for hit in matched.gaps]


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Kids' T-Shirt", "kids t shirt"),
        ("Salt & Pepper  Mill", "salt and pepper mill"),
        ("Chef\u2019s Knife, 8\u2033", "chefs knife 8"),
        ("ANTI-BACTERIAL", "anti bacterial"),
        ("", ""),
    ],
)
def test_text_is_compared_in_lower_case_without_punctuation(text, expected):
    assert normal(text) == expected


@pytest.mark.parametrize(
    "title,category,matched,gaps",
    [
        ("Stainless Steel Garlic Press", "Home & Kitchen", ["food_contact"], []),
        ("Kids Water Bottle with Straw", "", ["childrens_product", "food_contact"], []),
        ("Wooden Toy Train Set", "", ["toy"], []),
        ("Building Blocks 200 Pieces", "Toys & Games", ["toy"], []),
        # A category alone is enough: the name says nothing, the shelf does.
        ("Wooden Train Set", "Toys & Games > Vehicles", ["toy"], []),
        ("Soft Cotton Swaddle", "Baby Products > Nursery", ["childrens_product"], []),
        ("Magnetic Balls Fidget Toy 216 pcs", "", ["toy", "magnets"], []),
        ("Matte Lipstick Set", "", ["cosmetic"], []),
        ("Vitamin C Serum for Face", "", ["cosmetic"], []),
        ("Digital Forehead Thermometer", "", ["medical_device"], []),
        ("Vitamin D3 Softgels 5000 IU", "", ["dietary_supplement"], []),
        ("Mosquito Repellent Spray", "", ["pesticide"], []),
        ("Ultrasonic Pest Repeller 6 Pack", "", ["pesticide_device"], []),
        ("Bug Zapper Outdoor", "", ["pesticide_device"], []),
        ("Antibacterial Cutting Board", "", ["germ_claim", "food_contact"], []),
        ("Kills 99% of Germs Wipes", "", ["germ_claim"], []),
        ("Cotton Bath Towels 4 Pack", "", ["textile_label"], []),
        ("Women's Cotton T-Shirt", "", ["textile_label"], ["clothing_flammability"]),
        ("Rechargeable LED Desk Lamp, USB", "", [], ["powered"]),
        ("Electric Kettle 1.7L", "", ["food_contact"], ["powered"]),
        ("Phone Stand Adjustable Aluminum", "Cell Phones & Accessories", [], []),
    ],
)
def test_a_product_is_matched_by_words_in_its_name_and_category(title, category, matched, gaps):
    assert found(title, category) == (matched, gaps)


@pytest.mark.parametrize(
    "title,category",
    [
        # A word inside another word is not the word.
        ("Kettlebell 20 lb", ""),
        ("Wardrobe Organizer", ""),
        ("Strawberry Huller", ""),
        ("Socket Wrench Set", ""),
        # Phrases that use a rule's word for something else.
        ("Baby Shower Decorations Blue", ""),
        ("Makeup Brush Set 12 pcs", ""),
        ("Water Repellent Spray for Shoes", ""),
        ("Paper Towel Holder", ""),
        ("Shower Curtain Hooks", ""),
        ("Battery Organizer Case", ""),
        # A toy for an animal is not a child's plaything.
        ("Squeaky Dog Toys 5 Pack", "Pet Supplies > Dogs > Toys"),
        ("Plush Toys for Dogs", ""),
        # A magnet that holds knives is not one made to play with.
        ("Magnetic Knife Holder for Wall", ""),
    ],
)
def test_words_that_only_look_like_a_match_are_left_alone(title, category):
    assert found(title, category) == ([], [])


def test_an_air_purifier_that_claims_nothing_about_germs_matches_no_rule():
    # It still runs on mains power, which the rule set has no rule for.
    assert found("Air Purifier HEPA for Bedroom") == ([], ["powered"])


def test_a_phrase_that_is_taken_out_does_not_hide_another_match():
    # "medical grade" describes the silicone; the spatula still touches food.
    assert found("Medical Grade Silicone Spatula Set") == (["food_contact"], [])
    # The brush is not a cosmetic, the lipstick sold with it is.
    assert found("Makeup Brush and Lipstick Gift Set") == (["cosmetic"], [])


def test_a_claim_about_germs_turns_an_air_purifier_into_a_pest_control_device():
    assert found("Air Purifier with UV Light, kills germs") == (
        ["pesticide_device", "germ_claim"],
        ["powered"],
    )


def test_a_match_says_which_word_was_found_and_where():
    matched = match("Kids Water Bottle", "Home & Kitchen", CURRENT)
    assert [(hit.rule.key, hit.word, hit.where) for hit in matched.rules] == [
        ("childrens_product", "kid", "name"),
        ("food_contact", "water bottle", "name"),
    ]
    shelf = match("Wooden Train Set", "Toys & Games", CURRENT)
    assert [(hit.rule.key, hit.word, hit.where) for hit in shelf.rules] == [
        ("toy", "toy", "category")
    ]
    lamp = match("Desk Lamp", "", CURRENT)
    assert [(hit.gap.key, hit.word, hit.where) for hit in lamp.gaps] == [
        ("powered", "lamp", "name")
    ]


def test_matching_gives_the_same_answer_however_the_name_is_written():
    plain = found("kids water bottle")
    assert found("KIDS WATER-BOTTLE") == plain
    assert found("  Kids'   Water Bottles!! ") == plain


# --- over the API ---------------------------------------------------------------------------

FIGURES = "24.99,4.2,180,5200,900,22491.00,2,0.8,8,3,2"
SHELF = HEADER + "".join(
    f"B0RUL0000{number},{name},{brand},{KITCHEN},{FIGURES}\n"
    for number, name, brand in (
        (1, "Kids Water Bottle", "Alpha"),
        (2, "Kids Magnetic Toy Balls", "Beta"),
        (3, "Antibacterial Cutting Board", "Gamma"),
        (4, "Rechargeable Lamp", "Delta"),
        (5, "Phone Stand", "Epsilon"),
        (6, "Cotton Bath Towel", "Zeta"),
        (7, "Garlic Press", "Eta"),
    )
)
BOTTLE, BALLS, BOARD, LAMP, STAND, TOWEL, PRESS = (f"B0RUL0000{n}" for n in range(1, 8))
CHILDREN = (
    'Its name contains "kid". Children\'s products need third-party testing and a written '
    "Children's Product Certificate (U.S. Consumer Product Safety Commission)."
)


@pytest.fixture
def shelf(team):  # noqa: F811
    """Seven products with the same figures, so that only the rules tell them apart."""
    client, org, owner, researcher, _ = team
    add_tables(client, owner, org)
    load(client, researcher, org, SHELF)
    return team


def allowing(*keys):
    return mission(constraints={"allow_regulated": list(keys)})


def test_the_rule_set_can_be_read_by_anyone_in_the_workspace(team):  # noqa: F811
    client, org, _, _, viewer = team
    response = client.get(f"{API}/compliance/rules", headers=viewer.headers(org))
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["version"], body["as_of"]) == ("v1", "2026-12-24")
    assert "No match is not a clearance." in body["method"]
    assert [rule["key"] for rule in body["rules"] if rule["gate"]] == list(GATED)
    toy = next(rule for rule in body["rules"] if rule["key"] == "toy")
    assert toy == {
        "key": "toy",
        "label": "Toys",
        "regulator": "U.S. Consumer Product Safety Commission",
        "source_title": "Toy Safety",
        "source_url": "https://www.cpsc.gov/Business--Manufacturing/Business-Education/Toy-Safety",
        "read_on": "2026-12-23",
        "applies_to": (
            "Any object designed, manufactured, or marketed as a plaything for children under "
            "14 years of age."
        ),
        "requires": [
            "Compliance with the toy safety standard ASTM F963, which 16 CFR part 1250 makes "
            "mandatory.",
            "A Children's Product Certificate.",
            "The tracking label that children's products must carry.",
        ],
        "note": "",
        "gate": True,
    }
    food = next(rule for rule in body["rules"] if rule["key"] == "food_contact")
    assert food["requires"] == [] and food["gate"] is False
    assert [(gap["key"], gap["every_product"]) for gap in body["gaps"]] == [
        ("powered", False),
        ("clothing_flammability", False),
        ("prop65", True),
        ("amazon_policy", True),
        ("ip", True),
    ]
    assert client.get(f"{API}/compliance/rules").status_code == 401


def test_a_regulated_kind_is_blocked_until_the_mission_allows_it(shelf):
    client, org, _, researcher, viewer = shelf
    estimate = client.post(
        f"{API}/missions/estimate", json=mission(), headers=researcher.headers(org)
    ).json()
    assert estimate["ranking"]["counts"] == {
        "ranked": 4,
        "insufficient_evidence": 0,
        "excluded": 0,
        "blocked": 3,
    }
    assert estimate["ranking"]["blocked_kinds"] == [
        {"key": "childrens_product", "label": "Children's products", "count": 2},
        {"key": "germ_claim", "label": "Products that claim to control germs", "count": 1},
        {"key": "toy", "label": "Toys", "count": 1},
    ]

    run = finished(client, researcher, org)
    assert run["result"]["summary"] == "7 products fit your constraints. 4 of them are ranked."
    assert (
        "3 products are blocked, being of a regulated kind the mission does not allow: "
        "Children's products (2), Products that claim to control germs (1), Toys (1)."
    ) in run["result"]["notes"]
    found = opportunities(client, viewer, org, run["id"])
    assert [item["status"] for item in found["items"]] == ["ranked"] * 4 + ["blocked"] * 3
    items = by_asin(found)
    assert {asin for asin, item in items.items() if item["status"] == "blocked"} == {
        BOTTLE,
        BALLS,
        BOARD,
    }
    bottle = items[BOTTLE]
    assert (bottle["rank"], bottle["verdict"]) == (None, None)
    assert bottle["reason"] == (
        f"{CHILDREN} It is ranked only when the mission allows children's products."
    )
    # Two kinds hold the toy back: the first is spelled out, the second is named.
    assert items[BALLS]["reason"] == (
        f"{CHILDREN} It is ranked only when the mission allows children's products. The same "
        "holds for toys."
    )
    assert items[BOARD]["reason"] == (
        'Its name contains "antibacterial". Products that claim to control germs must be '
        "registered as pesticides by EPA, unless the claim is only that the product itself is "
        "protected (U.S. Environmental Protection Agency). It is ranked only when the mission "
        "allows products that claim to control germs."
    )

    one = opportunity(client, viewer, org, items[BALLS]["id"])
    assert [(gate["key"], gate["outcome"]) for gate in one["detail"]["gates"]] == [
        ("regulated.childrens_product", "blocked"),
        ("regulated.toy", "blocked"),
    ]
    checked = one["detail"]["compliance"]
    assert (checked["rule_set"], checked["rules_checked"]) == ("v1", 11)
    assert [
        (rule["key"], rule["gate"], rule["allowed"], rule["blocks"]) for rule in checked["matched"]
    ] == [
        ("childrens_product", True, False, True),
        ("toy", True, False, True),
        # Small magnets count in the score and never block by themselves.
        ("magnets", False, False, False),
    ]
    assert checked["matched"][2]["word"] == "magnetic" and checked["matched"][2]["where"] == "name"
    assert [gap["key"] for gap in checked["standing"]] == ["prop65", "amazon_policy", "ip"]

    # Allowing one of two kinds is not enough; allowing every kind that matched is.
    some = finished(client, researcher, org, allowing("childrens_product"))
    partly = by_asin(opportunities(client, viewer, org, some["id"]))
    assert (partly[BOTTLE]["status"], partly[BALLS]["status"]) == ("ranked", "blocked")
    assert partly[BALLS]["reason"].startswith('Its name contains "toy". Toys must meet the toy')
    assert partly[BALLS]["reason"].endswith("It is ranked only when the mission allows toys.")

    every = finished(client, researcher, org, allowing("childrens_product", "toy", "germ_claim"))
    assert every["result"]["ranking"]["counts"]["blocked"] == 0
    assert not any("regulated kind" in note for note in every["result"]["notes"])
    allowed = by_asin(opportunities(client, viewer, org, every["id"]))
    assert {item["status"] for item in allowed.values()} == {"ranked"}
    balls = opportunity(client, viewer, org, allowed[BALLS]["id"])
    assert balls["detail"]["gates"] == []
    assert [
        (rule["allowed"], rule["blocks"]) for rule in balls["detail"]["compliance"]["matched"]
    ] == [
        (True, False),
        (True, False),
        (False, False),
    ]
    # Being allowed does not make the rules go away: they are a caution against the result.
    against = doubts(balls)["regulated"]
    assert against["severity"] == "caution"
    assert against["text"] == (
        "Rules for children's products, toys and products with small magnets may apply to it. "
        "What they ask for is not in the cost limit, nor in the time it takes to launch."
    )
    assert against["evidence"] == ["rule.childrens_product", "rule.toy", "rule.magnets"]


def test_the_rules_that_match_count_in_the_score_and_no_match_is_not_full_marks(shelf):
    client, org, _, researcher, viewer = shelf
    run = finished(client, researcher, org, allowing("childrens_product", "toy", "germ_claim"))
    items = by_asin(opportunities(client, viewer, org, run["id"]))

    def read(asin):
        return opportunity(client, viewer, org, items[asin]["id"])

    def burden(one):
        found = metric(one, "compliance_burden")
        return found["value"], found["shown"], found["points"]

    stand, press, towel, bottle, balls = (read(a) for a in (STAND, PRESS, TOWEL, BOTTLE, BALLS))
    # The curve: 0 rules 85, 1 rule 60, 2 rules 40, 3 rules half way to 4 rules' 10.
    assert burden(stand) == ("0", "No rule matched", "85.0")
    assert burden(press) == ("1", "1 rule", "60.0")
    assert burden(towel) == ("1", "1 rule", "60.0")
    assert burden(bottle) == ("2", "2 rules", "40.0")
    assert burden(balls) == ("3", "3 rules", "25.0")
    # Same figures, so the order follows the rules: fewer rules, better place.
    assert (
        items[STAND]["rank"] < items[PRESS]["rank"] < items[BOTTLE]["rank"] < items[BALLS]["rank"]
    )

    found = metric(stand, "compliance_burden")
    assert (found["data_class"], found["age_days"], found["sources"]) == (
        "platform_estimate",
        None,
        1,
    )
    assert found["evidence"] == ["rule.set"]
    said = {finding["key"]: finding for finding in stand["detail"]["findings"]}
    assert said["rules_none"]["text"] == (
        "None of the 11 rules matched this product's name or category. That is not a "
        "clearance: the rule set holds only what could be read from regulators' pages."
    )
    assert said["rules_none"]["evidence"] == ["rule.set"]
    # Every result carries the limits of the check, whether a rule matched or not.
    limits = doubts(stand)["rules_limits"]
    assert limits["severity"] == "note" and limits["evidence"] == ["rule.set"]
    assert limits["text"] == (
        "The rule check compares words in the name and category with 11 rules read from "
        "regulators' pages. A product it does not flag is not cleared, and it knows nothing "
        "of California Proposition 65, Amazon's own rules and patents or trade marks."
    )
    assert "regulated" not in doubts(stand) and "regulated_scope" not in doubts(stand)

    # A page that states a duty is a caution; one that gives the scope only is a note.
    assert doubts(towel)["regulated"]["severity"] == "caution"
    assert doubts(towel)["regulated"]["text"].startswith(
        "Rules for clothing and household textiles may apply to it."
    )
    scope = doubts(press)["regulated_scope"]
    assert scope["severity"] == "note" and scope["evidence"] == ["rule.food_contact"]
    assert scope["text"] == (
        "Rules for things that touch food may apply to it, and the page that was read does "
        "not say what a seller must do. Nothing for them is in the sums."
    )
    assert "regulated" not in doubts(press)
    assert "Read the pages the rules come from." in levers(press)
    assert 'Recalls of products named "phone stand" were not looked up in this run.' in levers(
        stand
    )

    evidence = client.get(
        f"{API}/opportunities/{items[TOWEL]['id']}/evidence", headers=viewer.headers(org)
    ).json()
    facts = {fact["key"]: fact for fact in evidence}
    assert (facts["rule.set"]["kind"], facts["rule.set"]["value"]) == (
        "rule",
        "Version v1: 11 rules",
    )
    assert facts["rule.set"]["observed_on"] == "2026-12-24"
    label = facts["rule.textile_label"]
    assert (label["kind"], label["data_class"]) == ("rule", "platform_estimate")
    assert label["value"] == 'Matched by "towel" in its name'
    assert label["source"] == (
        "U.S. Federal Trade Commission: Threading Your Way Through the Labeling Requirements "
        "Under the Textile and Wool Acts"
    )
    assert label["observed_on"] == "2026-12-23"
    assert label["method"].startswith("A label that gives the fiber content")


def test_a_product_the_rule_set_has_no_rule_for_is_not_scored_on_rules_at_all(shelf):
    client, org, _, researcher, viewer = shelf
    run = finished(client, researcher, org)
    items = by_asin(opportunities(client, viewer, org, run["id"]))
    lamp = opportunity(client, viewer, org, items[LAMP]["id"])
    # A count that leaves out the rules nobody could read would be short, so none is given.
    assert metric(lamp, "compliance_burden") is None
    part = next(d for d in lamp["detail"]["dimensions"] if d["key"] == "compliance")
    assert part["points"] is None and part["missing"] == ["compliance_burden", "recalls"]
    assert lamp["detail"]["compliance"]["matched"] == []
    assert [(gap["key"], gap["word"]) for gap in lamp["detail"]["compliance"]["gaps"]] == [
        ("powered", "rechargeable")
    ]
    # It is still ranked: 0.07 less of its score is known than its neighbours'.
    assert (items[LAMP]["status"], items[LAMP]["known_weight"]) == ("ranked", "0.75")
    assert items[STAND]["known_weight"] == "0.82"
    missing = doubts(lamp)["no_rule_powered"]
    assert missing["severity"] == "caution" and missing["evidence"] == ["gap.powered"]
    assert missing["text"].startswith('Its name contains "rechargeable". The pages on radio')
    assert missing["text"].endswith(
        "This rule set has no rule for products with a battery, a plug or a radio."
    )
    assert "There is no rule here for batteries, mains power and radio." in levers(lamp)
    said = {finding["key"]: finding for finding in lamp["detail"]["findings"]}
    assert said["gap.powered"]["evidence"] == ["gap.powered"]
    assert "rules_none" not in said


def test_only_a_kind_that_blocks_can_be_allowed(shelf):
    client, org, _, researcher, _ = shelf
    for keys in (["magnets"], ["food_contact"], ["nonsense"], ["Toy"], "toy"):
        body = mission(constraints={"allow_regulated": keys})
        for path in ("missions/estimate", "missions"):
            refused = client.post(f"{API}/{path}", json=body, headers=researcher.headers(org))
            assert refused.status_code == 422, (keys, refused.text)
    # Naming a kind twice is the same as naming it once.
    twice = client.post(
        f"{API}/missions",
        json=mission(constraints={"allow_regulated": ["toy", "toy", "cosmetic"]}),
        headers=researcher.headers(org),
    )
    assert twice.status_code == 201, twice.text
    assert twice.json()["constraints"]["allow_regulated"] == ["toy", "cosmetic"]


def test_the_report_names_the_rules_and_says_what_the_check_is_not(shelf):
    client, org, _, researcher, viewer = shelf
    run = finished(client, researcher, org)
    report = client.get(f"{API}/runs/{run['id']}/report", headers=viewer.headers(org)).json()
    assert report["counts"]["blocked"] == 3
    held = {item["asin"]: item for item in report["not_ranked"]}
    assert set(held) == {BOTTLE, BALLS, BOARD}
    assert held[BALLS]["status"] == "blocked"
    assert held[BALLS]["rules"] == ["Children's products", "Toys", "Products with small magnets"]
    assert held[BALLS]["reason"].endswith("The same holds for toys.")
    ranked = {item["asin"]: item for item in report["ranked"]}
    assert ranked[STAND]["rules"] == [] and ranked[PRESS]["rules"] == ["Things that touch food"]
    assert report["limits"][3] == (
        "Product rules are checked by comparing words in a product's name and category with "
        "11 rules written from regulators' own pages. A match is a prompt to read the page. A "
        "product that is not flagged is not cleared."
    )
    assert report["limits"][4] == (
        "The rule check has nothing on: batteries, mains power and radio; the flammability of "
        "clothing; California Proposition 65; Amazon's own rules; patents or trade marks. "
        "Check them before ordering."
    )

    file = client.get(f"{API}/runs/{run['id']}/report/csv", headers=viewer.headers(org))
    rows = list(csv.DictReader(io.StringIO(file.text.lstrip("\ufeff"))))
    lines = {row["ASIN"]: row for row in rows}
    assert lines[BOARD]["Status"] == "Blocked" and lines[BOARD]["Score"] == ""
    assert lines[BOARD]["Rules that may apply"] == (
        "Products that claim to control germs; Things that touch food"
    )
    assert lines[BOARD]["Why it is not ranked"].startswith('Its name contains "antibacterial".')
    assert lines[TOWEL]["Rules that may apply"] == "Clothing and household textiles"
    assert lines[STAND]["Rules that may apply"] == ""
