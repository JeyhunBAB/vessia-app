from voxa_app.core.assistant import strip_markdown


def test_removes_double_asterisk_bold():
    assert strip_markdown("Hello **world**!") == "Hello world!"


def test_removes_double_underscore_bold():
    assert strip_markdown("__Bonjour__ tout le monde") == "Bonjour tout le monde"


def test_removes_inline_code():
    assert strip_markdown("Run `make api` to start") == "Run make api to start"


def test_removes_fenced_code_block():
    assert strip_markdown("Try:\n```bash\nmake api\n```") == "Try:\nmake api"


def test_removes_link_keeps_text():
    assert strip_markdown("See [the docs](https://example.com).") == "See the docs."


def test_removes_heading_marker():
    assert strip_markdown("## Voxa\nLine two") == "Voxa\nLine two"


def test_removes_bullet_marker():
    assert strip_markdown("- first\n- second") == "first\nsecond"


def test_plain_text_passes_through():
    assert strip_markdown("Bonjour, je suis Voxa.") == "Bonjour, je suis Voxa."


def test_combined_markdown():
    raw = "**Important:** see [docs](https://x.com) and run `make test`."
    assert strip_markdown(raw) == "Important: see docs and run make test."
