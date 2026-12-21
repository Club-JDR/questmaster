"""Tests for the sanctions table: the breaches under each article, their successive sanctions, on
Discord, and an infraction naming its breach with the sanction the table plans."""

import importlib.util
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from config.constants import (
    INFRACTION_SEVERITY_REMINDER,
    INFRACTION_SEVERITY_WARNING,
    RULE_BREACHES_MAX,
    SANCTIONS_SCALE,
)
from core.exceptions import ValidationError
from core.models import RuleArticle, RulesDiscordMessage, RuleVersion, User
from core.services.discord_outbox import DiscordOutboxService
from core.services.moderation import ModerationService
from core.services.rules import RulesService, clean_breaches
from core.services.rules_interaction import RulesInteractionService
from core.utils.rules_message import detail_embed, rules_messages

SANCTIONS_MIGRATION = "e7a1c4b9d2f6_rules_sanctions_table.py"
RULES_DRAFT_MIGRATION = "b8d4f1a6c2e7_import_the_rules_draft.py"
DEBATE = {
    "label": "Débat houleux",
    "steps": [{"level": "reminder"}, {"level": "warning"}, {"level": "ban", "detail": ""}],
}
ABSENCE = {"label": "Absence", "steps": [{"level": "role", "detail": " + avertissement "}]}


def _migration(name: str):
    path = Path(__file__).parents[2] / "migrations" / "versions" / name
    spec = importlib.util.spec_from_file_location(name[:-3], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def rules(db_session):
    for model in (RuleVersion, RuleArticle, RulesDiscordMessage):
        db_session.query(model).delete()
    return RulesService(outbox=DiscordOutboxService(discord_service=Mock()))


@pytest.fixture
def table(rules):
    """« Respect » with two breaches, published; returns the article and its breaches' ids."""
    article = rules.create(
        "general",
        {"title": "Respect", "body_md": "Respectez.", "breaches": [DEBATE, ABSENCE]},
    )
    rules.create("general", {"title": "Ponctualité", "body_md": "À l'heure."})
    rules.publish("general", None)
    return article, [b["id"] for b in article.breaches]


@pytest.fixture
def member(db_session):
    user = User(id="777000000000000001", name="Membre")
    db_session.add(user)
    db_session.flush()
    return user


# -- Writing the table -----------------------------------------------------------------------


def test_a_breach_gets_an_id_kept_across_changes(rules):
    article = rules.create("general", {"title": "Respect", "body_md": "R.", "breaches": [DEBATE]})
    [debate] = article.breaches
    assert len(debate["id"]) == 8
    assert debate["steps"] == [
        {"level": "reminder", "detail": ""},
        {"level": "warning", "detail": ""},
        {"level": "ban", "detail": ""},
    ]

    rules.update(article.id, {"breaches": [ABSENCE, {**debate, "label": " Débat "}]})

    absence, kept = article.breaches
    assert kept == {**debate, "label": "Débat"}
    assert absence["id"] != debate["id"]
    assert absence["steps"] == [{"level": "role", "detail": "+ avertissement"}]
    rules.update(article.id, {"title": "Le respect"})
    assert len(article.breaches) == 2  # not sent: kept


def test_an_unknown_or_repeated_id_is_a_new_breach():
    breaches = clean_breaches(
        [{**DEBATE, "id": "aaaaaaaa"}, {**ABSENCE, "id": "aaaaaaaa"}, {**DEBATE, "id": "zz"}],
        {"aaaaaaaa"},
    )
    assert breaches[0]["id"] == "aaaaaaaa"
    assert len({b["id"] for b in breaches}) == 3


@pytest.mark.parametrize(
    "breach",
    [
        {"label": " ", "steps": [{"level": "ban"}]},
        {"label": "x" * 151, "steps": [{"level": "ban"}]},
        {"label": "Rien", "steps": []},
        {"label": "Trop", "steps": [{"level": "warning"}] * 5},
        {"label": "Inconnue", "steps": [{"level": "prison"}]},
        {"label": "Longue", "steps": [{"level": "warning", "detail": "x" * 61}]},
        {"label": "Pas une liste", "steps": "ban"},
    ],
)
def test_a_breach_is_checked(rules, breach):
    with pytest.raises(ValidationError) as refused:
        rules.create("general", {"title": "R", "body_md": "R.", "breaches": [DEBATE, breach]})
    assert (refused.value.field, refused.value.details["index"]) == ("breaches", 1)


def test_an_article_has_ten_breaches_at_most(rules):
    with pytest.raises(ValidationError) as refused:
        rules.create(
            "general",
            {"title": "R", "body_md": "R.", "breaches": [DEBATE] * (RULE_BREACHES_MAX + 1)},
        )
    assert refused.value.details["limit"] == RULE_BREACHES_MAX


def test_the_table_is_published_with_the_article(rules, table):
    article, _ = table
    assert rules.published("general").articles[0]["breaches"] == article.breaches
    assert rules.draft("general").changes == 0
    rules.update(article.id, {"breaches": [DEBATE]})
    assert rules.draft("general").changes == 1


# -- On Discord ----------------------------------------------------------------------------


def test_the_channel_shows_each_article_s_sanctions(rules, table):
    version = rules.published("general")
    [message] = rules_messages(version)
    header, respect, punctuality = message["embeds"]
    assert SANCTIONS_SCALE in header["description"]
    assert respect["fields"] == [
        {
            "name": "Sanctions",
            "value": "• Débat houleux : Rappel à l'ordre → Avertissement → Ban\n"
            "• Absence : Retrait du rôle Joueur·euses + avertissement",
            "inline": False,
        }
    ]
    assert punctuality["fields"] == []
    detail = detail_embed("general", 1, version.articles[0])
    assert detail["fields"] == respect["fields"]


def test_a_version_without_a_table_says_nothing_of_it(rules):
    rules.create("general", {"title": "Respect", "body_md": "R."})
    version = rules.publish("general", None).version
    version.articles = [{k: v for k, v in a.items() if k != "breaches"} for a in version.articles]
    [message] = rules_messages(version)
    assert SANCTIONS_SCALE not in message["embeds"][0]["description"]
    assert message["embeds"][1]["fields"] == []


ADMIN_ROLE = "920000000000000001"


@pytest.fixture
def admin_role(test_app, monkeypatch):
    monkeypatch.setitem(test_app.config, "DISCORD_ADMIN_ROLE_ID", ADMIN_ROLE)


def _typing(value: str, member: str | None, roles: tuple = (ADMIN_ROLE,)) -> dict:
    options = [{"name": "article", "type": 3, "value": value, "focused": True}]
    if member:
        options.insert(0, {"name": "membre", "type": 6, "value": member})
    return {
        "type": 4,
        "member": {"user": {"id": "1"}, "roles": list(roles)},
        "data": {"name": "avertir", "options": options},
    }


@pytest.mark.usefixtures("admin_role")
def test_avertir_offers_the_breaches_and_what_the_table_plans(rules, table, member):
    article, (debate, absence) = table
    interactions = RulesInteractionService(rules)

    choices = interactions.handle(_typing("", None))["data"]["choices"]
    assert [(c["name"], c["value"]) for c in choices[:3]] == [
        ("Article 1 – Respect", str(article.id)),
        ("Article 1 · Débat houleux", f"{article.id}:{debate}"),
        ("Article 1 · Absence", f"{article.id}:{absence}"),
    ]
    ModerationService(rules_service=rules).create(
        member.id,
        {"reason": "Ton", "rule_article_id": article.id, "rule_breach_id": debate},
    )
    [chosen] = interactions.handle(_typing("debat", member.id))["data"]["choices"]
    assert chosen["name"] == "Article 1 · Débat houleux → 2e fois : Avertissement"


@pytest.mark.usefixtures("admin_role")
def test_avertir_hides_a_members_past_infractions_from_a_non_admin(rules, table, member):
    article, (debate, _) = table
    ModerationService(rules_service=rules).create(
        member.id,
        {"reason": "Ton", "rule_article_id": article.id, "rule_breach_id": debate},
    )

    answer = RulesInteractionService(rules).handle(_typing("debat", member.id, roles=()))

    [chosen] = answer["data"]["choices"]
    assert chosen["name"] == "Article 1 · Débat houleux"


# -- Infractions ---------------------------------------------------------------------------


def test_an_infraction_names_its_breach(rules, table, member):
    article, (debate, _) = table
    moderation = ModerationService(rules_service=rules)
    infraction = moderation.create(
        member.id, {"reason": "Ton", "rule_article_id": article.id, "rule_breach_id": debate}
    )
    assert moderation.cited_breach(infraction)["label"] == "Débat houleux"

    with pytest.raises(ValidationError) as refused:
        moderation.create(
            member.id, {"reason": "Ton", "rule_article_id": article.id, "rule_breach_id": "nope"}
        )
    assert refused.value.field == "rule_breach_id"

    moderation.update(infraction.id, {"rule_article_id": article.id})
    assert infraction.rule_breach_id is None
    moderation.update(infraction.id, {"rule_article_id": None})
    assert infraction.rule_article_id is None


def test_a_breach_added_since_moves_the_infraction_to_the_version_in_force(rules, table, member):
    article, _ = table
    moderation = ModerationService(rules_service=rules)
    infraction = moderation.create(member.id, {"reason": "Ton", "rule_article_id": article.id})
    first = infraction.rule_version_id
    rules.update(article.id, {"breaches": [*article.breaches, {**DEBATE, "label": "Insulte"}]})
    rules.publish("general", None)
    insult = article.breaches[-1]["id"]

    moderation.update(infraction.id, {"rule_article_id": article.id, "rule_breach_id": insult})

    assert infraction.rule_version_id != first
    assert moderation.cited_breach(infraction)["label"] == "Insulte"


def test_the_table_plans_the_next_sanction(rules, table, member):
    article, (debate, absence) = table
    moderation = ModerationService(rules_service=rules)

    plan = moderation.planned_sanction(member.id, article.id, debate)
    assert (plan.occurrence, plan.step["level"], plan.warnings) == (1, "reminder", 0)

    for severity in (INFRACTION_SEVERITY_REMINDER, INFRACTION_SEVERITY_WARNING):
        moderation.create(
            member.id,
            {
                "reason": "Ton",
                "severity": severity,
                "rule_article_id": article.id,
                "rule_breach_id": debate,
            },
        )
    plan = moderation.planned_sanction(member.id, article.id, debate)
    assert (plan.occurrence, plan.step["level"], plan.warnings) == (3, "ban", 1)
    moderation.create(
        member.id, {"reason": "Ton", "rule_article_id": article.id, "rule_breach_id": debate}
    )
    assert moderation.planned_sanction(member.id, article.id, debate).step["level"] == "ban"
    assert moderation.planned_sanction(member.id, article.id, absence).occurrence == 1
    with pytest.raises(ValidationError) as refused:
        moderation.planned_sanction(member.id, article.id, "nope")
    assert refused.value.field == "rule_breach_id"


# -- The club's table, as the migration writes it ------------------------------------------


def test_the_club_s_table_passes_the_admins_checks():
    table = _migration(SANCTIONS_MIGRATION)
    titles = {(d, t) for d, _, t, _, _ in _migration(RULES_DRAFT_MIGRATION).RULES}
    for (document, title), rows in table.TABLE.items():
        assert (document, title) in titles
        breaches = json.loads(table._breaches(rows))
        assert clean_breaches(breaches, {b["id"] for b in breaches}) == breaches, title
    assert sum(len(rows) for rows in table.TABLE.values()) == 17
