import pytest


def pagination_cases(entity_type):
    """Return page counts, current pages and expected buttons for one handler.

    Each expected button is a (type, text, value, action_id) tuple, so the tests check the
    element type and the handler routing as well as the label and the page value.
    """
    previous_action = f"view_{entity_type}_action_prev"
    next_action = f"view_{entity_type}_action_next"

    return [
        pytest.param((1, 1, []), id="one-page"),
        pytest.param((2, 1, [("button", "Next", "2", next_action)]), id="two-first"),
        pytest.param((2, 2, [("button", "Previous", "1", previous_action)]), id="two-last"),
        pytest.param((3, 1, [("button", "Next", "2", next_action)]), id="three-first"),
        pytest.param(
            (
                3,
                2,
                [
                    ("button", "Previous", "1", previous_action),
                    ("button", "Next", "3", next_action),
                ],
            ),
            id="three-middle",
        ),
        pytest.param((3, 3, [("button", "Previous", "2", previous_action)]), id="three-last"),
    ]


@pytest.fixture
def action_buttons():
    """Return a helper listing the type, text, value and action id of each action-block element."""

    def _action_buttons(blocks):
        return [
            (button["type"], button["text"]["text"], button["value"], button["action_id"])
            for block in blocks
            if block.get("type") == "actions"
            for button in block["elements"]
        ]

    return _action_buttons
