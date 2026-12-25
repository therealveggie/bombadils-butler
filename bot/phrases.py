"""Finds the phrases from the command list in what the game master said."""

import re

from bot.commands import CommandList


class PhraseBook:
    """The instant phrases and trigger words of every command.

    `before` is what was said just before, because a hesitation can split a phrase in two.
    """

    def __init__(self, commands: CommandList) -> None:
        self._instant = [
            (phrase, text)
            for text, guidance in commands.guidance()
            for phrase in guidance.instant_phrases
        ]
        self._triggers = [
            (word, text)
            for text, guidance in commands.guidance()
            for word in guidance.trigger_words
        ]

    def instant_command(self, speech: str, before: str = "") -> str | None:
        """Return the command to send at once, or None."""
        return next(
            (text for phrase, text in self._instant if _completes(phrase, speech, before)), None
        )

    def triggered_commands(self, speech: str, before: str = "") -> set[str]:
        """Return the commands that the speech hints at."""
        return {text for word, text in self._triggers if _completes(word, speech, before)}


def _completes(phrase: str, speech: str, before: str) -> bool:
    """Tell whether the speech holds the phrase, or the end of one that began just before."""
    words, earlier = plain_words(speech), plain_words(before)
    return _contains(words, phrase) or (
        _contains(f"{earlier} {words}", phrase) and not _contains(earlier, phrase)
    )


def plain_words(speech: str) -> str:
    """Lowercase the speech and drop its punctuation, as in the command list's phrases."""
    return " ".join(re.findall(r"[a-z0-9']+", speech.lower().replace("\u2019", "'")))


def _contains(words: str, phrase: str) -> bool:
    # The spaces make sure that "inn" doesn't match "inner".
    return f" {phrase} " in f" {words} "
