"""Finds the phrases from the command list in what the game master said."""

import re

from bot.commands import CommandList


class PhraseBook:
    """The instant phrases and trigger words of every command."""

    def __init__(self, commands: CommandList) -> None:
        self._instant = [
            (phrase, text)
            for text, guidance in commands.complete()
            for phrase in guidance.instant_phrases
        ]
        self._triggers = [
            (word, text)
            for text, guidance in commands.complete()
            for word in guidance.trigger_words
        ]

    def instant_command(self, speech: str) -> str | None:
        """Return the command to send at once, or None."""
        words = _plain_words(speech)
        return next((text for phrase, text in self._instant if _contains(words, phrase)), None)

    def triggered_commands(self, speech: str) -> set[str]:
        """Return the commands that the speech hints at."""
        words = _plain_words(speech)
        return {text for word, text in self._triggers if _contains(words, word)}


def _plain_words(speech: str) -> str:
    """Lowercase the speech and drop its punctuation, as in the command list's phrases."""
    return " ".join(re.findall(r"[a-z0-9']+", speech.lower().replace("\u2019", "'")))


def _contains(words: str, phrase: str) -> bool:
    # The spaces make sure that "inn" doesn't match "inner".
    return f" {phrase} " in f" {words} "
