import re
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator
from rest_framework.exceptions import ValidationError


_URL_VALIDATOR = URLValidator(schemes=["http", "https"])
_LINK_PATTERN = re.compile(
    r"(?:[a-z][a-z0-9+.-]*:)?//[^\s<>\"']+"
    r"|(?<![\w@])(?:[\w-]+\.)+[^\W\d_]{2,}(?::\d+)?(?:[/?#][^\s<>\"']*)?",
    re.IGNORECASE,
)
_ERROR = "Разрешены только ссылки на youtube.com и его поддомены."


def validate_youtube_url(value):
    """Проверить фактическое имя хоста в ссылке."""
    if not value:
        return
    try:
        _URL_VALIDATOR(value)
        parsed = urlsplit(value)
        host = (parsed.hostname or "").lower()
        if (
            not (host == "youtube.com" or host.endswith(".youtube.com"))
            or parsed.username is not None
            or parsed.password is not None
            or "\\" in value
        ):
            raise ValueError
    except (DjangoValidationError, ValueError):
        raise ValidationError(_ERROR, code="external_link")


def validate_material_links(value):
    """Проверить ссылки в обычном тексте, Markdown и HTML, включая домены без схемы."""
    for match in _LINK_PATTERN.finditer(value):
        link = match.group().rstrip(".,;:!?)]}")
        if link.startswith("//"):
            link = "https:" + link
        elif "://" not in link:
            link = "https://" + link
        validate_youtube_url(link)
