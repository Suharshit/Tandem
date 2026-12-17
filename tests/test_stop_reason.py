"""The stop message a refused line leaves names the verb and the reason, never the typed text."""

from freefall.server.dispatch import stop_reason


def test_a_client_error_names_the_verb_and_the_error_code():
    assert stop_reason("type", "off_target_window: hwnd 0x1") == (
        "type failed: off_target_window (the shared app's window was not where Tandem expected; "
        "keep it open and not minimized)"
    )
    assert stop_reason("click", "element_gone") == "click failed: element_gone"


def test_a_gate_denial_names_its_reason():
    assert stop_reason("press", None, "sends: return (not confirmed)") == "press denied: sends: return (not confirmed)"


def test_nothing_known_keeps_the_generic_message():
    assert stop_reason("type", None) == "type failed or denied"


def test_the_typed_text_is_never_part_of_it():
    assert "secret" not in stop_reason("type", "bad_command: type secret words")
