from clickforme.i18n import get_missing_translation_keys


def test_translation_catalog_has_no_missing_keys() -> None:
    assert get_missing_translation_keys() == {}
