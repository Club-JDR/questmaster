"""Form-parsing utilities extracting structured data from form-shaped mappings.

Flask-free: callers pass the mapping (``request.form``, an API payload or a
plain dict).
"""


def get_classification(data):
    """Parse classification fields from a form-shaped mapping.

    Args:
        data: Form-shaped mapping to read from.

    Returns:
        Dict mapping classification keys to integer scores.
        Keys come from fields prefixed with 'class-'.
    """
    source = data
    prefix = "class-"
    classification = {}
    for key in source:
        if key.startswith(prefix):
            clean_key = key[len(prefix) :]
            try:
                classification[clean_key] = int(source[key])
            except ValueError, TypeError:
                classification[clean_key] = 0
    return classification


def get_ambience(data):
    """Parse ambience checkboxes from form data dict.

    Args:
        data: Form data dict.

    Returns:
        List of selected ambience values.
    """
    return [a for a in ("chill", "serious", "comic", "epic") if data.get(a)]


def parse_restriction_tags(data):
    """Parse restriction tags from form data.

    Args:
        data: Form data dict containing optional 'restriction_tags' key.

    Returns:
        Stripped tag string, or None if absent.
    """
    raw = data.get("restriction_tags", "")
    return raw.strip() or None
