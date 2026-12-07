from jobforge.executor import _answer_question, _lookup_answer


def test_country_scoped_answer_wins():
    answers = {
        "work_authorization": "Yes, authorized in the US",
        "work_authorization@DE": "Yes, EU Blue Card holder",
    }
    assert _lookup_answer(answers, "work_authorization", "DE").startswith("Yes, EU")
    assert _lookup_answer(answers, "work_authorization", "NL") == "Yes, authorized in the US"
    assert _lookup_answer(answers, "work_authorization") == "Yes, authorized in the US"


def test_answer_question_respects_country():
    answers = {"requires_sponsorship@DE": "No", "requires_sponsorship": "Yes"}
    assert _answer_question("Will you require visa sponsorship?", answers, "DE") == "No"
    assert _answer_question("Will you require visa sponsorship?", answers, "FR") == "Yes"


def test_unknown_question_returns_none():
    assert _answer_question("What is your favourite colour?", {}, "DE") is None
