"""Home content service: the editable texts of the public site's home page.

Each text is an ``app_setting`` row, kept only when it differs from the default
below: clearing one brings the default back. The figures, games, sessions and
news of the page come from ``ShowcaseService`` and ``ContentService``, the
« Adhérez » text from the season's membership tier.
"""

import logging
import secrets
from urllib.parse import urlsplit

from core.exceptions import NotFoundError, ValidationError
from core.extensions import cache, db
from core.repositories.setting import SettingRepository
from core.services.showcase import ShowcaseService
from core.utils.preview import PREVIEW_MAX_AGE

logger = logging.getLogger(__name__)

HOME_TITLE_MAX = 80
HOME_TEXT_MAX = 5000
HOME_PILLARS = 3

_PREVIEW_CACHE_KEY = "site_home_preview:{}"

#: One line each; ``*…*`` in ``hero_title`` is the coloured part.
HOME_TITLES = {
    "hero_label": "Association de jeu de rôle",
    "hero_title": "Des histoires à vivre, *ensemble.*",
    "club_title": "Le club en bref",
    "pillar_1_title": "Une communauté sur Discord",
    "pillar_2_title": "Débutant·es bienvenu·es",
    "pillar_3_title": "One-shots et campagnes",
    "questmaster_title": "QuestMaster, l'application du club",
    "association_title": "Une association de passionné·es",
}

#: Markdown.
HOME_TEXTS = {
    "hero_text": (
        "Le Club JDR rassemble des rôlistes francophones de tous horizons qui jouent en ligne, "
        "sur Discord : one-shots et campagnes, de la fantasy médiévale à la science-fiction, "
        "débutants ou confirmés."
    ),
    "club_text": (
        "Toute l’année, des passionné·es se retrouvent en ligne autour du jeu de rôle pour "
        "partager de belles aventures, que ce soit le temps d’une découverte ou d’une grande "
        "histoire à vivre ensemble."
    ),
    "pillar_1_text": (
        "Tout se passe sur notre serveur Discord : on y lance les parties, on y discute de nos "
        "dernières aventures, on s'y donne des conseils et on y prépare les prochaines séances. "
        "Passez dire bonjour, l'ambiance est détendue !"
    ),
    "pillar_2_text": (
        "Jamais joué ? Aucun souci : des tables de découverte vous attendent, avec des "
        "meneur·euses de jeu qui vous expliquent les règles au fil de la partie. Pas besoin de "
        "matériel ni de connaissances, juste l'envie de jouer. En plus tout est gratuit !"
    ),
    "pillar_3_text": (
        "Une histoire à vivre le temps d’une soirée (un *one-shot*) ou une grande aventure à "
        "partager sur plusieurs mois (une *campagne*) : à vous de choisir ! Enquête horrifique, "
        "épopée fantastique, science-fiction… Il y a mille univers à explorer et autant "
        "d’histoires à raconter ensemble."
    ),
    "questmaster_text": (
        "Nos parties s'organisent sur QuestMaster : les MJ y publient leurs annonces, les "
        "joueur·euses s'y inscrivent en un clic avec leur compte Discord, et le salon de la "
        "partie est créé automatiquement sur le serveur."
    ),
    "signup_note": (
        "Pour vous inscrire, rejoignez le serveur Discord, puis connectez-vous à QuestMaster "
        "avec le même compte Discord."
    ),
    "association_text": (
        "Le Club JDR est une association loi 1901, créée en décembre 2022 et animée par des "
        "bénévoles."
    ),
}

#: ``association_text``'s default once a donation link is set.
ASSOCIATION_TEXT_WITH_DONATION = (
    f"{HOME_TEXTS['association_text']}\n\n"
    "Envie de nous donner un coup de pouce ? Un don, même petit, nous aide à faire vivre le "
    "club, ses outils en ligne et ses événements."
)

#: Every editable field; ``donation_url`` has no default (no link shown).
HOME_FIELDS = (*HOME_TITLES, *HOME_TEXTS, "donation_url")


def _storage_key(name: str) -> str:
    """The ``app_setting`` key of a field (the first two predate the others)."""
    return name if name in ("association_text", "donation_url") else f"site_home_{name}"


class HomeContentService:
    """Read and edit the home page's texts and the site's donation link."""

    def __init__(self, repository: SettingRepository | None = None):
        self.repo = repository or SettingRepository()

    def get(self) -> dict[str, str | None]:
        """Return every field as the site shows it.

        Returns:
            Field names (``HOME_FIELDS``) and the edited value, else the default;
            ``donation_url`` is None when unset. The default association text
            calls for donations only when there is a link.
        """
        return self._with_defaults(self._edited())

    def _edited(self) -> dict[str, str | None]:
        """The stored value of every field, None for those left at their default."""
        stored = self.repo.get_map()
        return {name: stored.get(_storage_key(name)) or None for name in HOME_FIELDS}

    @staticmethod
    def _with_defaults(edited: dict[str, str | None]) -> dict[str, str | None]:
        """Fill the fields left blank with their default."""
        defaults = {**HOME_TITLES, **HOME_TEXTS}
        if edited["donation_url"]:
            defaults["association_text"] = ASSOCIATION_TEXT_WITH_DONATION
        return {name: value or defaults.get(name) for name, value in edited.items()}

    def get_donation_url(self) -> str | None:
        """Return the donation form the site links to.

        Returns:
            The link, or None when unset (the site then shows no donation link).
        """
        setting = self.repo.get_by_key(_storage_key("donation_url"))
        return (setting.value or None) if setting else None

    def update(self, values: dict[str, str | None], updated_by_id: str | None = None) -> None:
        """Change some fields in one transaction, and have the site reload its pages.

        Args:
            values: Field names and new values; blank, None or the default itself
                goes back to the default.
            updated_by_id: Discord ID of the editor.

        Raises:
            ValidationError: If a field is unknown, too long, or the donation link
                is not an absolute https URL (nothing is then stored).
        """
        cleaned = {name: self._clean(name, value) for name, value in values.items()}
        for name, value in cleaned.items():
            if value:
                self.repo.upsert(_storage_key(name), value, updated_by_id)
            else:
                self.repo.delete_by_key(_storage_key(name))
        db.session.commit()
        ShowcaseService.purge_site_pages()
        logger.info(f"Home page updated ({', '.join(sorted(cleaned))}) by user {updated_by_id}")

    def create_preview(self, values: dict[str, str | None]) -> str:
        """Keep unsaved values for an hour, for a preview of the page on the site.

        Args:
            values: Field names and values, as for ``update``; those left out are
                the current ones.

        Returns:
            The preview's token: random, it is all that opens the preview.

        Raises:
            ValidationError: Same rules as ``update``.
        """
        cleaned = {name: self._clean(name, value) for name, value in values.items()}
        token = secrets.token_urlsafe(24)
        home = self._with_defaults({**self._edited(), **cleaned})
        cache.set(_PREVIEW_CACHE_KEY.format(token), home, timeout=PREVIEW_MAX_AGE)
        return token

    def get_preview(self, token: str) -> dict[str, str | None]:
        """Return the fields of a preview.

        Args:
            token: Token given by ``create_preview``.

        Returns:
            Every field, as ``get`` does.

        Raises:
            NotFoundError: If the preview is unknown or expired.
        """
        home = cache.get(_PREVIEW_CACHE_KEY.format(token))
        if home is None:
            raise NotFoundError("Invalid or expired preview link", resource_type="preview")
        return home

    def _clean(self, name: str, value: str | None) -> str:
        """Validate a field.

        Args:
            name: Field name.
            value: The value sent.

        Returns:
            The value to store, empty for the default one (which then keeps
            following the code).

        Raises:
            ValidationError: If the field is unknown or its value invalid.
        """
        if name not in HOME_FIELDS:
            raise ValidationError(f"Unknown field '{name}'.", field=name)
        text = (value or "").replace("\r\n", "\n").strip()
        if name == "donation_url":
            return self._clean_donation_url(text)
        if name in HOME_TITLES:
            text, maximum = " ".join(text.split()), HOME_TITLE_MAX
        else:
            maximum = HOME_TEXT_MAX
        if len(text) > maximum:
            raise ValidationError(f"Text is at most {maximum} characters.", field=name)
        defaults = {HOME_TITLES.get(name), HOME_TEXTS.get(name)}
        if name == "association_text":
            defaults.add(ASSOCIATION_TEXT_WITH_DONATION)
        return "" if text in defaults else text

    @staticmethod
    def _clean_donation_url(url: str) -> str:
        """Validate the donation link: an absolute https URL, or nothing.

        Args:
            url: The trimmed link.

        Returns:
            The link to store, empty to clear it.

        Raises:
            ValidationError: If set but not an absolute https URL.
        """
        if not url:
            return ""
        try:
            parts = urlsplit(url)
        except ValueError:  # a malformed host
            parts = None
        if parts is None or parts.scheme != "https" or not parts.netloc:
            raise ValidationError(
                "The donation link must be an absolute https URL.", field="donation_url"
            )
        return url
