import helpdesk_api
import helpdesk_mcp


def test_packages_import() -> None:
    assert helpdesk_api.__doc__
    assert helpdesk_mcp.__doc__
