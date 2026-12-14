from a2ui_service.domain.templates import express_string


def test_express_string_escapes_quotes_backslashes_and_controls() -> None:
    assert express_string('a"b\\c\nd') == '"a\\"b\\\\c d"'
