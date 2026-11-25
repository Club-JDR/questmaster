"""Tests for MediaService: upload checks, WebP conversion, variants, delete guard."""

from io import BytesIO
from unittest.mock import patch

import pytest
from PIL import Image

from config.constants import MEDIA_KIND_DOCUMENT, MEDIA_KIND_IMAGE
from core.exceptions import ResourceInUseError, ValidationError
from core.services.media import MediaService
from core.services.system import SystemService
from core.utils.media import media_srcset, media_url, variant_path
from tests.constants import TEST_ADMIN_USER_ID
from tests.factories import MediaFactory, PageFactory, PostFactory, SystemFactory


def _image_bytes(fmt="PNG", size=(1500, 900), mode="RGB", exif=None):
    buffer = BytesIO()
    image = Image.new(mode, size, (200, 30, 90) if mode == "RGB" else (200, 30, 90, 128))
    kwargs = {"exif": exif} if exif is not None else {}
    image.save(buffer, fmt, **kwargs)
    return buffer.getvalue()


@pytest.fixture
def service(db_session, tmp_path):
    return MediaService(root=tmp_path, max_bytes=5 * 1024 * 1024)


def test_upload_image_converts_to_webp_with_variants(service, tmp_path):
    media = service.upload(
        _image_bytes(), "Affiche AG.png", {"alt_text": "Affiche de l'AG"}, TEST_ADMIN_USER_ID
    )

    assert media.kind == MEDIA_KIND_IMAGE
    assert media.mime == "image/webp"
    assert media.path.endswith(f"{media.uuid}.webp")
    assert (media.width, media.height) == (1500, 900)
    assert media.original_name == "Affiche AG.png"
    with Image.open(tmp_path / media.path) as stored:
        assert stored.format == "WEBP"
        assert stored.width == 1500
    for width in (320, 640, 1280):
        with Image.open(tmp_path / variant_path(media.path, width)) as variant:
            assert variant.width == width
    assert not (tmp_path / variant_path(media.path, 1920)).exists()


def test_upload_downscales_wide_images_to_1920(service, tmp_path):
    media = service.upload(
        _image_bytes("JPEG", (2400, 1200)), "large.jpg", {"is_decorative": True}, None
    )

    assert (media.width, media.height) == (1920, 960)
    assert media.is_decorative is True
    assert media.alt_text is None


def test_upload_strips_exif_metadata(service, tmp_path):
    exif = Image.Exif()
    exif[0x010F] = "Fabricant secret"  # Make
    media = service.upload(
        _image_bytes("JPEG", (400, 300), exif=exif), "photo.jpg", {"alt_text": "Photo"}, None
    )

    with Image.open(tmp_path / media.path) as stored:
        assert not stored.getexif()


def test_upload_keeps_transparency(service, tmp_path):
    media = service.upload(
        _image_bytes("PNG", (300, 300), mode="RGBA"), "logo.png", {"alt_text": "Logo"}, None
    )

    with Image.open(tmp_path / media.path) as stored:
        assert stored.mode == "RGBA"


def test_a_conversion_failing_half_way_leaves_no_file(service, tmp_path):
    original = MediaService._write_webp
    written = []

    def fail_on_the_third(self, image, width, path):
        if len(written) == 2:
            (self.root / path).write_bytes(b"partial")
            raise OSError("disk full")
        written.append(path)
        return original(self, image, width, path)

    with patch.object(MediaService, "_write_webp", fail_on_the_third), pytest.raises(OSError):
        service.upload(_image_bytes(), "a.png", {"alt_text": "A"}, None)

    assert len(written) == 2
    assert [f for f in tmp_path.rglob("*") if f.is_file()] == []


def test_upload_pdf_is_stored_as_document(service, tmp_path):
    content = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"

    media = service.upload(content, "statuts.pdf", {"alt_text": "Statuts 2026"}, None)

    assert media.kind == MEDIA_KIND_DOCUMENT
    assert media.path.endswith(".pdf")
    assert (tmp_path / media.path).read_bytes() == content


@pytest.mark.parametrize(
    ("content", "name"),
    [
        (b"", "empty.png"),
        (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "x.svg"),
        (b"GIF89a this is not really a gif", "fake.gif"),
        (b"<?php echo 'hi'; ?>", "shell.php.png"),
    ],
)
def test_upload_rejects_non_images(service, content, name):
    with pytest.raises(ValidationError) as excinfo:
        service.upload(content, name, {"alt_text": "x"}, None)
    assert excinfo.value.field == "file"


def test_upload_rejects_unsupported_format(service):
    content = _image_bytes("BMP", (50, 50))

    with pytest.raises(ValidationError) as excinfo:
        service.upload(content, "image.bmp", {"alt_text": "x"}, None)
    assert excinfo.value.field == "file"


def test_upload_rejects_too_large_files(db_session, tmp_path):
    service = MediaService(root=tmp_path, max_bytes=100)
    content = _image_bytes()

    with pytest.raises(ValidationError) as excinfo:
        service.upload(content, "big.png", {"alt_text": "x"}, None)
    assert excinfo.value.code == "TOO_LARGE"


def test_upload_requires_alt_text_for_informative_images(service, tmp_path):
    content = _image_bytes()

    with pytest.raises(ValidationError) as excinfo:
        service.upload(content, "photo.png", {"alt_text": "  "}, None)
    assert excinfo.value.field == "alt_text"
    assert not any(tmp_path.rglob("*.webp"))


def test_update_description(service, db_session):
    media = MediaFactory(db_session)

    service.update_description(media.id, {"alt_text": "Nouvelle description"})

    assert media.alt_text == "Nouvelle description"


def test_delete_removes_files(service, tmp_path):
    media = service.upload(_image_bytes("PNG", (700, 400)), "a.png", {"alt_text": "A"}, None)
    files = [tmp_path / media.path, tmp_path / variant_path(media.path, 640)]
    assert all(f.exists() for f in files)

    service.delete(media.id)

    assert not any(f.exists() for f in files)


def test_delete_refuses_media_in_use(service, db_session):
    media = MediaFactory(db_session)
    PageFactory(db_session, og_image_media_id=media.id)

    with pytest.raises(ResourceInUseError) as excinfo:
        service.delete(media.id)
    assert excinfo.value.code == "RESOURCE_IN_USE"
    assert service.count_references(media.id) == 1


@pytest.mark.parametrize("factory", [PageFactory, PostFactory])
@pytest.mark.parametrize("width", [None, 320])
def test_delete_refuses_media_in_a_text(service, db_session, factory, width):
    media, unused = MediaFactory(db_session, width=640), MediaFactory(db_session)
    path = variant_path(media.path, width) if width else media.path
    factory(db_session, body_md=f"Avant ![carte](https://ailleurs.test/media/{path}) après")

    with pytest.raises(ResourceInUseError):
        service.delete(media.id)
    assert service.count_references(media.id) == 1
    assert service.count_references(unused.id) == 0


def test_system_icon_from_media_library_sets_icon_url(db_session):
    media = MediaFactory(db_session, width=320)
    system = SystemFactory(db_session)

    SystemService().update(system.id, {"icon_media_id": str(media.id)})

    assert system.icon_media_id == media.id
    assert system.icon == media_url(media)
    assert MediaService().count_references(media.id) == 1


def test_resolve_image_rejects_documents(db_session):
    document = MediaFactory(db_session, kind=MEDIA_KIND_DOCUMENT, mime="application/pdf")
    service = MediaService()

    with pytest.raises(ValidationError) as exc:
        service.resolve_image(document.id)
    assert exc.value.field == "icon_media_id"
    with pytest.raises(ValidationError) as exc:
        service.resolve_image("abc", field="cover_media_id")
    assert exc.value.field == "cover_media_id"
    assert MediaService().resolve_image("") == (None, None)


def test_media_urls_use_variants():
    class _Media:
        path = "2026/11/abc.webp"
        kind = MEDIA_KIND_IMAGE
        width = 1500

    base = "https://club-jdr.fr/media"
    assert media_url(_Media, base_url=base) == f"{base}/2026/11/abc.webp"
    assert media_url(_Media, 600, base_url=base) == f"{base}/2026/11/abc-640.webp"
    assert media_url(_Media, 1400, base_url=base) == f"{base}/2026/11/abc.webp"
    assert media_srcset(_Media, base_url=base) == (
        f"{base}/2026/11/abc-320.webp 320w, {base}/2026/11/abc-640.webp 640w, "
        f"{base}/2026/11/abc-1280.webp 1280w, {base}/2026/11/abc.webp 1500w"
    )
