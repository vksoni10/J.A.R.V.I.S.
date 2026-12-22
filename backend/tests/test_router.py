"""Tests for the rule-based router: what it answers, and when it admits it is unsure."""

from app.agents.router import (
    CLEAR_WIN_CONFIDENCE,
    INTENTS,
    NO_EVIDENCE_CONFIDENCE,
    STRONG,
    RuleRouter,
)

router = RuleRouter()
CONFIDENT = 0.7  # the supervisor's default threshold


def route(text: str):
    return router.route(text)


def test_clear_requests_are_recognised_with_confidence() -> None:
    examples = {
        "Remind me to call mum tomorrow": "tasks",
        "Search the web for cheap flights": "research",
        "Summarize the PDF I uploaded": "documents",
        "Launch Chrome": "computer",
        "Write a Python function that sorts a list": "coding",
        "Remember that I prefer dark mode": "memory",
        "Tell me a joke": "chat",
    }
    for text, intent in examples.items():
        decision = route(text)
        assert decision.intent == intent, text
        assert decision.confidence >= CONFIDENT and decision.source == "rules", text


def test_greetings_and_thanks_are_confident_chat() -> None:
    for text in ("Hey there!", "Good night!", "Thanks a lot", "Hi JARVIS, how are you today?"):
        decision = route(text)
        assert decision.intent == "chat" and decision.confidence >= CONFIDENT, text


def test_a_greeting_never_hides_the_real_request() -> None:
    assert route("Hey JARVIS, remind me to call mum").intent == "tasks"
    assert route("Thanks! Now open the calculator").intent == "computer"
    assert route("Hello, what's the latest news on AI agents?").intent == "research"


def test_no_clue_words_means_unsure_not_chat() -> None:
    for text in (
        "Which clauses in my lease mention subletting?",
        "What did the minister announce?",
        "",
    ):
        decision = route(text)
        assert decision.intent == "chat" and decision.confidence == NO_EVIDENCE_CONFIDENCE, text
        assert decision.confidence < CONFIDENT


def test_thin_evidence_is_unsure() -> None:
    decision = route("Where is that file?")  # one weak hint: the word "file"
    assert decision.intent == "computer" and decision.confidence < CONFIDENT


def test_conflicting_evidence_is_unsure_and_the_first_mentioned_area_wins_ties() -> None:
    decision = route("Search for flights and add a task to book them")  # equal evidence each side
    assert decision.confidence < CONFIDENT
    assert decision.intent == "research"  # mentioned first
    assert route("Add a task to book flights and search for hotels").intent == "tasks"


def test_clearly_more_evidence_for_one_area_wins_even_when_two_are_mentioned() -> None:
    decision = route("Look up the latest news and add a task to read it")  # 6 points against 3
    assert decision.intent == "research" and decision.confidence >= CONFIDENT
    assert decision.needs_plan  # the second half is for the planner


def test_plurals_match_singular_phrases() -> None:
    assert route("What tasks do I have today?").intent == "tasks"
    assert route("Show me my reminders").intent == "tasks"
    assert route("Rename the files in my Downloads folder").intent == "computer"


def test_a_folder_called_documents_is_a_computer_request() -> None:
    assert route("Show me what's inside my Documents folder").intent == "computer"
    assert route("Create a new folder called Projects in Documents").intent == "computer"
    assert route("What does my contract say about termination?").intent == "documents"


def test_phrases_are_counted_once() -> None:
    scores, _, matched = router.score("What is the latest news?")
    assert matched == ["latest news"]  # not "latest" and "news" separately
    assert scores["research"] == STRONG


def test_the_text_is_not_case_or_punctuation_sensitive() -> None:
    assert (
        route("REMIND ME TO CALL MUM!!!").intent == route("remind me to call mum").intent == "tasks"
    )


def test_the_decision_explains_itself() -> None:
    decision = route("Remind me to call mum")
    assert decision.matched == ("remind me",)
    assert decision.scores["tasks"] == STRONG and set(decision.scores) == set(INTENTS)
    assert decision.confidence >= CLEAR_WIN_CONFIDENCE


def test_multi_step_requests_are_flagged_for_planning() -> None:
    plans = [
        "Research LangGraph and then save a report",
        "Look up the best laptops and make a comparison table",
        "Organize my Downloads folder, then tell me what you moved",
        "Search the web for flights and add the cheapest to my tasks",
    ]
    for text in plans:
        assert route(text).needs_plan, text


def test_single_step_requests_are_not_flagged() -> None:
    for text in (
        "Remind me to call mum",
        "What's the latest news?",
        "Forget what I said about the project deadline",  # touches two areas, but only one step
        "Hi there",
        "",
    ):
        assert not route(text).needs_plan, text


def test_every_intent_has_phrases() -> None:
    from app.agents.router import PHRASES, SOCIAL

    assert set(PHRASES) == set(INTENTS) | {SOCIAL}
    assert all(PHRASES[intent] for intent in PHRASES)
