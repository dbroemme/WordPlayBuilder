"""Word lists and the shared interface for game engines."""
from abc import ABC, abstractmethod
from collections import deque
from pathlib import Path
import re


def normalize(word):
    return str(word).strip().lower().replace('’', "'")


class Lexicon:
    """Load words from local text files, including any custom additions."""
    def __init__(self, *paths):
        self.words = set()
        for path in paths:
            for line in Path(path).read_text(encoding='utf-8').splitlines():
                word = normalize(line)
                if word and not word.startswith('#'):
                    self.words.add(word)

    def __contains__(self, word):
        return normalize(word) in self.words

    def require(self, word):
        word = normalize(word)
        if not re.fullmatch('[a-z]{2,20}', word):
            raise ValueError('Use words of 2–20 letters (A–Z) for these grid games.')
        if word not in self:
            raise ValueError(f'“{word}” is not in the local dictionary. Add it to extra_words.txt if appropriate.')
        return word

    def neighbors(self, word):
        for i in range(len(word)):
            for letter in 'abcdefghijklmnopqrstuvwxyz':
                candidate = word[:i] + letter + word[i+1:]
                if candidate != word and candidate in self.words:
                    yield candidate

    def ladder(self, start, end, limit):
        """Find a shortest ladder, or return None if it takes too many moves."""
        queue = deque([(start, [start])])
        seen = {start}
        while queue:
            word, path = queue.popleft()
            if word == end:
                return path
            if len(path) - 1 >= limit:
                continue
            for neighbor in self.neighbors(word):
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))
        return None


class Game(ABC):
    """Each game builds a puzzle, prepares it for display, and checks answers."""
    key = ''
    label = ''

    @abstractmethod
    def build(self, fields, lexicon):
        """Check author input and return puzzle data that can be stored as JSON."""

    @abstractmethod
    def public(self, puzzle):
        """Return the data players need, without any hidden answers."""

    @abstractmethod
    def check(self, puzzle, answer, lexicon):
        """Check an answer and return (solved, message)."""


class Registry(dict):
    def register(self, game):
        if not game.key or game.key in self:
            raise ValueError('Each game must have a unique nonempty key.')
        self[game.key] = game
        return game
