"""The user guide's copy: its Markdown files become read-only articles of the help centre.

Each file of the guide's folder is one article (its name is the slug): a header of ``key: value``
lines, then the detail. ``flask sync-help-guide`` runs at each deploy; a test checks the files.
The admins' search settings on a guide article (other wordings, put forward) are kept.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path

from slugify import slugify

from config.constants import (
    HELP_AUDIENCES,
    HELP_BODY_MAX_LENGTH,
    HELP_CATEGORY_MAX_LENGTH,
    HELP_RESERVED_SLUGS,
    HELP_SLUG_MAX_LENGTH,
    HELP_SOURCE_GUIDE,
    HELP_SUMMARY_MAX_LENGTH,
    HELP_TITLE_MAX_LENGTH,
)
from core.exceptions import ValidationError
from core.extensions import db
from core.models import HelpArticle
from core.repositories.help import HelpArticleRepository
from core.services.help import RULES_SLUG, article_search_texts, check_link_path, clean_wordings
from core.utils.help_text import GuideFile, parse_guide_file
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)

_REQUIRED = {
    "title": HELP_TITLE_MAX_LENGTH,
    "summary": HELP_SUMMARY_MAX_LENGTH,
    "category": HELP_CATEGORY_MAX_LENGTH,
}
_KNOWN_KEYS = frozenset({*_REQUIRED, "audience", "link", "related", "wordings", "order"})


@dataclass
class GuideSync:
    """What a copy changed.

    Attributes:
        created: Slugs of the new articles.
        updated: Slugs of the articles whose text changed.
        removed: Slugs of the articles whose file is gone.
    """

    created: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)


def read_guide(directory: Path) -> list[GuideFile]:
    """Read the guide's files.

    Args:
        directory: Its folder (one ``<slug>.md`` per article).

    Returns:
        The files, by name.

    Raises:
        ValueError: If a file has no header, or a header line is not understood.
    """
    return [
        parse_guide_file(path.stem, path.read_text(encoding="utf-8"))
        for path in sorted(directory.glob("*.md"))
    ]


def _file_errors(guide: GuideFile, slugs: set[str]) -> list[str]:
    """What is wrong with one file, given every slug it may point to."""
    errors = []
    header = guide.header
    if guide.slug != slugify(guide.slug, max_length=HELP_SLUG_MAX_LENGTH):
        errors.append("its name must be a slug (lower case, dashes)")
    if guide.slug in HELP_RESERVED_SLUGS:
        errors.append("its name is a page of the help centre")
    if RULES_SLUG.fullmatch(guide.slug):
        errors.append("its name is kept for the rules' articles")
    errors += [f"unknown key {key}" for key in sorted(set(header) - _KNOWN_KEYS)]
    for key, limit in _REQUIRED.items():
        value = header.get(key) or ""
        if not value or len(value) > limit:
            errors.append(f"{key} is required, {limit} characters at most")
    if len(guide.body) > HELP_BODY_MAX_LENGTH:
        errors.append(f"the detail takes {HELP_BODY_MAX_LENGTH} characters at most")
    if header.get("audience", HELP_AUDIENCES[0]) not in HELP_AUDIENCES:
        errors.append(f"audience is one of {', '.join(HELP_AUDIENCES)}")
    if not str(header.get("order", "0")).isdigit():
        errors.append("order is a whole number")
    errors += [f"related {s} does not exist" for s in header.get("related", []) if s not in slugs]
    for check in (
        lambda: check_link_path(header.get("link"), "link"),
        lambda: clean_wordings(header.get("wordings"), "wordings"),
    ):
        try:
            check()
        except ValidationError as exc:
            errors.append(f"{exc.field}: {exc.message}")
    return errors


def guide_errors(files: list[GuideFile], other_slugs: set[str]) -> list[str]:
    """What is wrong with the guide's files.

    Args:
        files: The files (``read_guide``).
        other_slugs: The other articles' slugs (FAQ, rules): a file can't take one, and may point
            to one.

    Returns:
        One line per problem, ``<slug>: <what>``; empty when all is right.
    """
    slugs = {guide.slug for guide in files} | other_slugs
    errors = [f"{guide.slug}: {e}" for guide in files for e in _file_errors(guide, slugs)]
    errors += [
        f"{g.slug}: another article (FAQ, rules) has this slug"
        for g in files
        if g.slug in other_slugs
    ]
    return errors


def _apply(article: HelpArticle, guide: GuideFile) -> bool:
    """Copy a file's texts on its article; whether any changed."""
    header = guide.header
    values = {
        "title": header["title"],
        "summary": header["summary"],
        "body_md": guide.body,
        "category": header["category"],
        "audience": header.get("audience") or HELP_AUDIENCES[0],
        "link_path": check_link_path(header.get("link"), "link"),
        "related": list(header.get("related", [])),
        "wordings": clean_wordings(header.get("wordings"), "wordings"),
        "position": int(header.get("order") or 0),
        "published": True,
        "discord": False,
    }
    changed = any(getattr(article, key) != value for key, value in values.items())
    for key, value in values.items():
        setattr(article, key, value)
    return changed


class HelpGuideService:
    """Copy the guide's files to the articles' table."""

    def __init__(self, repository=None):
        self.repo = repository or HelpArticleRepository()

    def check(self, files: list[GuideFile]) -> list[str]:
        """What is wrong with the guide's files, against the articles in the database.

        Args:
            files: The files.

        Returns:
            One line per problem; empty when all is right.
        """
        others = {a.slug for a in self.repo.get_all() if a.source != HELP_SOURCE_GUIDE}
        return guide_errors(files, others)

    def sync(self, files: list[GuideFile]) -> GuideSync:
        """Copy the files: new articles, changed texts, articles whose file is gone removed.

        Args:
            files: The files (checked first: nothing changes if one is wrong).

        Returns:
            What changed.

        Raises:
            ValidationError: If a file is wrong (``details["errors"]`` lists why).
        """
        errors = self.check(files)
        if errors:
            raise ValidationError(
                "The guide's files are wrong.",
                code="HELP_GUIDE_INVALID",
                details={"errors": errors},
            )
        result = GuideSync()
        existing = {a.slug: a for a in self.repo.get_guide()}
        for guide in files:
            article = existing.pop(guide.slug, None)
            new = article is None
            if new:
                article = HelpArticle(slug=guide.slug, source=HELP_SOURCE_GUIDE)
            changed = _apply(article, guide)
            article_search_texts(article)
            if new or changed:
                article.updated_at = now_utc()
                (result.created if new else result.updated).append(guide.slug)
            if new:
                self.repo.add(article)
        for slug, article in existing.items():
            self.repo.delete(article)
            result.removed.append(slug)
        db.session.commit()
        logger.info(
            f"Help guide copied: {len(result.created)} new, {len(result.updated)} changed, "
            f"{len(result.removed)} removed"
        )
        return result
