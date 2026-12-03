from .core import Game, Lexicon, Registry
from .grid import LetterGrid, one_letter_apart
from .word_games import Crossword, WordLadder, WordMaze


def default_registry():
    registry = Registry()
    for game in (Crossword(), WordLadder(), WordMaze()):
        registry.register(game)
    return registry
