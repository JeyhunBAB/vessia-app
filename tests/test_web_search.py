from vessia_app.adapters.web_search import WebSearchClient
from vessia_app.config import Settings


SAMPLE_SEARCH_HTML = """
<div class="result results_links results_links_deep web-result ">
  <div class="links_main links_deep result__body">
    <h2 class="result__title">
      <a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.timeanddate.com%2Fworldclock%2Ffrance%2Fparis&amp;rut=123">Current Local Time in Paris, Paris, France - timeanddate.com</a>
    </h2>
    <div class="result__extras">
      <div class="result__extras__url">
        <a class="result__url" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.timeanddate.com%2Fworldclock%2Ffrance%2Fparis&amp;rut=123">www.timeanddate.com/worldclock/france/paris</a>
      </div>
    </div>
    <a class="result__snippet" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.timeanddate.com%2Fworldclock%2Ffrance%2Fparis&amp;rut=123"><b>Current</b> local time in France - <b>Paris</b>. Get Paris&#x27;s weather and area codes.</a>
  </div>
</div>
"""


def test_web_search_parser_extracts_title_url_and_snippet():
    client = WebSearchClient(Settings())

    results = client._parse_results(SAMPLE_SEARCH_HTML, limit=3)

    assert len(results) == 1
    assert results[0].title == "Current Local Time in Paris, Paris, France - timeanddate.com"
    assert results[0].url == "https://www.timeanddate.com/worldclock/france/paris"
    assert results[0].snippet == "Current local time in France - Paris. Get Paris's weather and area codes."