"""N+1 guard for the Jinja card fragment (the dashboard's live refresh, same serialisation)."""

from uuid import uuid4

from tests.api.test_query_counts import _add_games, _query_count


def test_card_fragment_queries_do_not_grow_with_games(
    client, db_session, mock_discord_lookups, count_queries
):
    """Five open games cost the same queries as one in the card fragment."""
    tag = f"Cards {uuid4().hex[:8]}"
    url = f"/annonces/cards/?name={tag}"

    _add_games(db_session, tag, 1)
    with_one = _query_count(client, count_queries, url, {})

    _add_games(db_session, tag, 4)
    with_five = _query_count(client, count_queries, url, {})

    assert with_five == with_one
