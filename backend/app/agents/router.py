"""Rule-based routing: decide what a message is about in microseconds, without a language model.

Most messages are easy to classify from a few telling words ("remind me", "latest news", "write a
function"). This module scores every intent from phrases it finds in the message, using the
prefix tree from Step 9 so each position in the text costs one short walk. If one intent clearly
wins, we are done. If the evidence is thin or conflicting, the Supervisor asks the language model
instead.

Standard library only (plus our own prefix tree).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.algorithms.trie import Trie, tokenize

INTENTS = ("chat", "research", "documents", "tasks", "computer", "coding", "memory")
SOCIAL = "social"  # greetings and thanks: tracked separately from the chat intent

STRONG, MEDIUM, WEAK = 3.0, 1.5, 0.75  # how much a matched phrase counts

# A winner needs at least this much evidence AND at least twice the runner-up's.
MIN_WINNING_SCORE = STRONG
MIN_LEAD_RATIO = 2.0

CLEAR_WIN_CONFIDENCE = 0.75
SOCIAL_CONFIDENCE = 0.85  # a greeting or thanks and nothing else
UNSURE_CONFIDENCE = 0.5
# No clue words at all. That is NOT evidence of ordinary conversation: it is "the rules do not
# know". Chat is the best guess, but it must not be trusted.
NO_EVIDENCE_CONFIDENCE = 0.55


def _phrases(strong: str = "", medium: str = "", weak: str = "") -> list[tuple[str, float]]:
    """Phrases are written separated by '|'."""
    result: list[tuple[str, float]] = []
    for text, weight in ((strong, STRONG), (medium, MEDIUM), (weak, WEAK)):
        result.extend((phrase.strip(), weight) for phrase in text.split("|") if phrase.strip())
    return result


PHRASES: dict[str, list[tuple[str, float]]] = {
    # Pleasantries. Counted on their own, so "Hey JARVIS, remind me to call mum" is about the
    # reminder and the greeting does not compete with it.
    SOCIAL: _phrases(
        strong=(
            "hi|hello|hey|yo|hi there|hello there|hey there|hi jarvis|hello jarvis|hey jarvis|"
            "good morning|good afternoon|good evening|good night|goodbye|bye|see you|thanks|"
            "thank you|cheers|how are you|what s up|nice to meet you"
        ),
    ),
    "chat": _phrases(
        strong=(
            "who are you|what can you do|tell me a joke|tell me about yourself|"
            "what do you think|recommend a|i feel|i am bored"
        ),
        medium="joke|story|poem|why is|why do|difference between|opinion",
        weak="explain|tell me",
    ),
    "research": _phrases(
        strong=(
            "latest news|search the web|search online|search for|look up|google|news about|"
            "current price|price of|stock price|weather|forecast|who won|recent development|"
            "latest development|latest release|release note|what are people saying|"
            "find information|find out about|research|on the internet|online"
        ),
        medium="latest|news|recent|current|website|article|trending|update on",
        weak="today|now",
    ),
    "documents": _phrases(
        strong=(
            "my document|my note|uploaded|the pdf|this pdf|my pdf|the document|this document|"
            "in the document|my contract|the contract|my resume|knowledge base|the paper|"
            "according to my|from my note|the proposal|the two report"
        ),
        medium="document|pdf|docx|paper|contract|resume|note|proposal|report|summarize the",
        weak="section on|key date",
    ),
    "tasks": _phrases(
        strong=(
            "remind me|reminder|add a task|add task|new task|my task|task do i have|to do list|"
            "todo|what s due|due this week|due tomorrow|due today|due date|deadline|as done|"
            "set a reminder|schedule a|schedule the|snooze|agenda|my schedule|appointment|to do"
        ),
        medium="task|due|schedule|meeting|calendar|priority",
    ),
    "computer": _phrases(
        strong=(
            "open the calculator|open calculator|open notepad|open chrome|open the browser|"
            "launch|organize my|organise my|organize the|organize files|find all files|"
            "find all pdf|find the file|create a folder|create a new folder|new folder|"
            "take a screenshot|screenshot|rename the file|rename the photo|copy this to|"
            "clipboard|move the file|delete the file|download folder|my desktop|"
            "documents folder|pictures folder|music folder|videos folder|desktop folder|"
            "home folder|my documents folder"
        ),
        medium="open|folder|download|desktop|app|application|file|directory|rename|window",
    ),
    "coding": _phrases(
        strong=(
            "write a function|write a python|python script|python function|javascript|typescript|"
            "sql query|regex|regular expression|stack trace|traceback|exception|syntax error|"
            "unit test|pull request|git commit|docker|api endpoint|time complexity|big o|"
            "algorithm|binary search|linked list|recursion|indexerror|typeerror|valueerror|"
            "keyerror|null pointer|debug|refactor|my code|this code|the code|code review|"
            "compile error|segmentation fault|quicksort|mergesort|bubble sort|hash map|"
            "dynamic programming"
        ),
        medium=(
            "code|function|bug|error|python|java|rust|html|css|react|sql|variable|class|loop|"
            "array|script|compile|library|programming|program"
        ),
    ),
    "memory": _phrases(
        strong=(
            "remember that|remember i|remember my|remember this|remember it|please remember|"
            "don t forget that|do you remember|what do you remember|what did i tell you|"
            "forget that|forget what|forget about|my name is|call me|from now on|i prefer|"
            "my favorite|my favourite|what s my|what is my|what do i like|i told you"
        ),
        medium="remember|forget|memory|i like|i love|i hate",
    ),
}

# Words that mean "do this, and then that": the request needs a multi-step plan.
_SEQUENCE_CUES = re.compile(
    r"\b(and then|then|after that|afterwards|followed by|"
    r"and (?:save|write|create|make|generate|build|prepare|compile|send|email|add|remind|"
    r"tell|put|store|export|list|show|move|delete))\b"
)

_NO_STEM_ENDINGS = ("ss", "us", "is", "ws", "as")


def _stem(word: str) -> str:
    """Cheap plural handling, so "tasks", "files" and "reports" match "task", "file", "report"."""
    if len(word) > 3 and word.endswith("s") and not word.endswith(_NO_STEM_ENDINGS):
        return word[:-1]
    return word


def _words(text: str) -> tuple[str, ...]:
    return tuple(_stem(word) for word in tokenize(text))


def _build_trie() -> Trie[list[tuple[str, float]]]:
    trie: Trie[list[tuple[str, float]]] = Trie()
    for intent, entries in PHRASES.items():
        for phrase, weight in entries:
            key = _words(phrase)
            existing = trie.get(key)
            if existing is None:
                trie.insert(key, [(intent, weight)])
            else:
                existing.append((intent, weight))
    return trie


@dataclass(frozen=True)
class RouteDecision:
    intent: str
    confidence: float
    source: str  # "rules", "llm" or "fallback"
    needs_plan: bool = False
    scores: dict[str, float] = field(default_factory=dict)
    matched: tuple[str, ...] = ()  # the phrases that decided it, for the explanation view


class RuleRouter:
    def __init__(self) -> None:
        self._trie = _build_trie()

    def score(self, text: str) -> tuple[dict[str, float], dict[str, int], list[str]]:
        """Evidence per intent, where in the text each intent was first mentioned, and the
        phrases found. Matching is left to right, taking the longest phrase at each position."""
        words = _words(text)
        scores = dict.fromkeys((*INTENTS, SOCIAL), 0.0)
        first_seen: dict[str, int] = {}
        matched: list[str] = []
        position = 0
        while position < len(words):
            hit = self._trie.longest_prefix_of(words[position:])
            if hit is None:
                position += 1
                continue
            key, entries = hit
            matched.append(" ".join(str(word) for word in key))
            for intent, weight in entries:
                scores[intent] += weight
                first_seen.setdefault(intent, position)
            position += len(key)
        return scores, first_seen, matched

    def route(self, text: str) -> RouteDecision:
        scores, first_seen, matched = self.score(text)
        social = scores.pop(SOCIAL)
        ranked = sorted(
            INTENTS,
            key=lambda intent: (
                -scores[intent],
                first_seen.get(intent, len(text)),
                INTENTS.index(intent),
            ),
        )
        best, runner_up = ranked[0], ranked[1]
        top, second = scores[best], scores[runner_up]
        needs_plan = self.needs_planning(text, scores)

        non_chat_best = max(scores[i] for i in INTENTS if i != "chat")
        if social >= STRONG and non_chat_best < STRONG and scores["chat"] < STRONG:
            # A greeting or thanks, with nothing concrete asked.
            return RouteDecision(
                "chat", SOCIAL_CONFIDENCE, "rules", needs_plan, scores, tuple(matched)
            )
        if top == 0:
            return RouteDecision("chat", NO_EVIDENCE_CONFIDENCE, "rules", needs_plan, scores)
        if top >= MIN_WINNING_SCORE and top >= MIN_LEAD_RATIO * second:
            confidence = CLEAR_WIN_CONFIDENCE + min(0.2, (top - second) * 0.05)
            return RouteDecision(
                best, round(confidence, 2), "rules", needs_plan, scores, tuple(matched)
            )
        # Thin or conflicting evidence: report our best guess, but say we are unsure.
        return RouteDecision(best, UNSURE_CONFIDENCE, "rules", needs_plan, scores, tuple(matched))

    @staticmethod
    def needs_planning(text: str, scores: dict[str, float]) -> bool:
        """Does the request ask for several things in sequence or across areas?"""
        if _SEQUENCE_CUES.search(" ".join(tokenize(text))):
            return True
        # Two separate areas count as two steps only when the request joins them with "and".
        strong_areas = [i for i in INTENTS if i != "chat" and scores[i] >= STRONG]
        return len(strong_areas) >= 2 and "and" in tokenize(text)
