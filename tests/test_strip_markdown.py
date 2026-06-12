from vessia_app.core.assistant import sanitize_spoken_text, strip_emojis, strip_markdown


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
    assert strip_markdown("## Vessia\nLine two") == "Vessia\nLine two"


def test_removes_bullet_marker():
    assert strip_markdown("- first\n- second") == "first\nsecond"


def test_plain_text_passes_through():
    assert strip_markdown("Bonjour, je suis Vessia.") == "Bonjour, je suis Vessia."


def test_combined_markdown():
    raw = "**Important:** see [docs](https://x.com) and run `make test`."
    assert strip_markdown(raw) == "Important: see docs and run make test."


def test_strip_emojis_smiley():
    assert strip_emojis("Hello 😊 friend!") == "Hello friend!"


def test_strip_emojis_multiple():
    assert strip_emojis("🎉🎊 Ça va? 👍") == "Ça va?"


def test_strip_emojis_with_skin_tone_modifier():
    assert strip_emojis("Salut 👋🏽 ami") == "Salut ami"


def test_strip_emojis_zwj_sequence():
    assert strip_emojis("Family 👨‍👩‍👧 here") == "Family here"


def test_strip_emojis_flag():
    assert strip_emojis("Bonjour 🇫🇷 monde") == "Bonjour monde"


def test_strip_emojis_misc_symbols():
    assert strip_emojis("It's sunny ☀ today") == "It's sunny today"


def test_strip_emojis_keeps_plain_text():
    assert strip_emojis("Bonjour, je suis Vessia.") == "Bonjour, je suis Vessia."


def test_strip_emojis_collapses_double_spaces():
    assert strip_emojis("hi 😀  there") == "hi there"


def test_sanitize_spoken_text_strips_cjk_for_supported_language():
    assert sanitize_spoken_text("Did you do anything特别 yesterday?", "en") == "Did you do anything yesterday?"


def test_sanitize_spoken_text_keeps_non_cjk_text_for_supported_language():
    assert sanitize_spoken_text("Ça va très bien.", "fr") == "Ça va très bien."


def test_sanitize_spoken_text_keeps_russian_for_supported_language():
    assert sanitize_spoken_text("Привет, как дела?", "ru") == "Привет, как дела?"


def test_sanitize_spoken_text_leaves_unknown_language_unchanged():
    assert sanitize_spoken_text("你好", "zh") == "你好"
