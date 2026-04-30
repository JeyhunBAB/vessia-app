import pytest

from vessia_app.adapters.trello import TrelloClient, TrelloError
from vessia_app.config import Settings


def test_trello_requires_configuration():
    client = TrelloClient(Settings(trello_api_key="", trello_api_token="", trello_board_id=""))

    assert client.is_configured is False


def test_trello_resolves_list_by_name():
    client = TrelloClient(Settings(trello_api_key="key", trello_api_token="token", trello_board_id="board"))
    board = {"lists": [{"id": "1", "name": "Inbox"}, {"id": "2", "name": "Doing"}]}

    assert client._find_list(board, "inbox")["id"] == "1"


def test_trello_missing_list_reports_available_lists():
    client = TrelloClient(Settings(trello_api_key="key", trello_api_token="token", trello_board_id="board"))
    board = {"lists": [{"id": "1", "name": "Inbox"}]}

    with pytest.raises(TrelloError, match="Available lists: Inbox"):
        client._find_list(board, "Review")
