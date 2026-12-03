"""Grid bounds, neighboring squares, and path checks."""
from dataclasses import dataclass


def one_letter_apart(first, second):
    return len(first) == len(second) and sum(a != b for a, b in zip(first, second)) == 1


@dataclass
class LetterGrid:
    rows: list

    def __post_init__(self):
        if not self.rows or not self.rows[0] or any(len(row) != len(self.rows[0]) for row in self.rows):
            raise ValueError('A grid must be a nonempty rectangle.')

    def contains(self, row, column):
        return 0 <= row < len(self.rows) and 0 <= column < len(self.rows[0])

    def neighbors(self, row, column):
        for r, c in ((row-1,column), (row+1,column), (row,column-1), (row,column+1)):
            if self.contains(r, c):
                yield r, c

    def trace(self, path):
        """Read the letters along a path. Each step must touch the previous square."""
        seen = set()
        letters = []
        previous = None
        for cell in path:
            if not isinstance(cell, (list, tuple)) or len(cell) != 2 or any(type(v) is not int for v in cell):
                raise ValueError('Choose valid grid squares.')
            r, c = cell
            if not self.contains(r, c) or (r,c) in seen:
                raise ValueError('Stay on the grid and use each square once.')
            if previous is not None and (r,c) not in self.neighbors(*previous):
                raise ValueError('Move up, down, left, or right one square at a time.')
            seen.add((r, c))
            letters.append(self.rows[r][c])
            previous = (r, c)
        return ''.join(letters)
