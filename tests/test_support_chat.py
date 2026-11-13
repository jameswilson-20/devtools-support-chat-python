from src.support_chat import SupportRequest, choose_route


def test_release_diagnostic_question_uses_developer_route():
    request = SupportRequest("v-1", "What happened?", "release-7", "worker stopped")
    assert choose_route(request) == "developer-support"


def test_general_question_uses_general_route():
    request = SupportRequest("v-2", "Where are settings?", "", "")
    assert choose_route(request) == "general-support"
