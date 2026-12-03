import json
import re
from .core import Game, normalize
from .crossword_tools import analyze_layout
from .grid import LetterGrid, one_letter_apart
from .maze_tools import RULES, check_network, place_words, populate_maze, read_layout, read_words


class WordLadder(Game):
    key, label = 'ladder', 'Word ladder'

    def build(self, fields, lexicon):
        start = lexicon.require(fields.get('start', ''))
        end = lexicon.require(fields.get('end', ''))
        try:
            limit = int(fields.get('limit', 8))
        except (ValueError, TypeError):
            raise ValueError('Choose a whole-number move limit.')
        if len(start) != len(end) or start == end:
            raise ValueError('Choose different start and end words of the same length.')
        if len(start) > 8 or not 1 <= limit <= 12:
            raise ValueError('Ladders support up to 8 letters and 1–12 moves.')
        if not lexicon.ladder(start, end, limit):
            raise ValueError('No ladder exists within that move limit. Try another pair or more moves.')
        return dict(start=start, end=end, limit=limit)

    def public(self, puzzle):
        return dict(puzzle)

    def check(self, puzzle, answer, lexicon):
        if not isinstance(answer, str):
            return False, 'Enter your ladder as words separated by spaces or new lines.'
        words = [normalize(w) for w in re.split(r'[\s,]+', answer.strip()) if w]
        if not words or words[0] != puzzle['start'] or words[-1] != puzzle['end']:
            return False, 'Include the start word and finish at the target word.'
        if len(words) - 1 > puzzle['limit']:
            return False, f"Use at most {puzzle['limit']} moves."
        for a, b in zip(words, words[1:]):
            if b not in lexicon:
                return False, f'“{b}” is not in the local dictionary.'
            if not one_letter_apart(a, b):
                return False, f'Change exactly one letter between “{a}” and “{b}”.'
        return True, f'You made it in {len(words) - 1} moves!'


class Crossword(Game):
    key, label = 'crossword', 'Crossword'

    def build(self, fields, lexicon):
        if fields.get('crossword_layout'):
            try:
                layout = json.loads(fields['crossword_layout'])
            except (TypeError,ValueError):
                raise ValueError('The crossword board could not be read. Reopen the editor and try again.')
            # Incomplete boards can be saved privately; publication checks every entry.
            return analyze_layout(layout,lexicon)['draft']
        entries = []
        for line in fields.get('entries', '').splitlines():
            if not line.strip():
                continue
            word, separator, clue = line.partition('|')
            if not separator or not clue.strip() or len(clue.strip()) > 200:
                raise ValueError('Each line needs WORD | clue (clues up to 200 characters).')
            entries.append((lexicon.require(word), clue.strip()))
        if not 2 <= len(entries) <= 15 or len({w for w, _ in entries}) != len(entries):
            raise ValueError('Use 2–15 different words, each with a clue.')
        # Start with the longest word, then attach words at matching letters.
        entries.sort(key=lambda item: len(item[0]), reverse=True)
        grid, placed = {}, []
        def fits(word, r, c, dr, dc):
            before, after = (r-dr, c-dc), (r+dr*len(word), c+dc*len(word))
            if before in grid or after in grid:
                return False
            crossings = 0
            for i, ch in enumerate(word):
                cell = (r+dr*i, c+dc*i)
                if cell in grid:
                    if grid[cell] != ch or any(p['direction'] == ('down' if dr else 'across') and cell in p['cells'] for p in placed):
                        return False
                    crossings += 1
                elif (cell[0]+dc, cell[1]+dr) in grid or (cell[0]-dc, cell[1]-dr) in grid:
                    return False
            return crossings > 0
        remaining = list(entries)
        while remaining:
            progress = False
            for word, clue in remaining[:]:
                candidate = None
                if not placed:
                    candidate = (0, 0, 0, 1)
                else:
                    for (gr, gc), char in list(grid.items()):
                        for i, letter in enumerate(word):
                            if char != letter:
                                continue
                            for dr, dc in ((0, 1), (1, 0)):
                                r, c = gr-dr*i, gc-dc*i
                                if fits(word, r, c, dr, dc):
                                    candidate = r, c, dr, dc
                                    break
                            if candidate:
                                break
                        if candidate:
                            break
                if candidate:
                    r, c, dr, dc = candidate
                    cells = [(r+dr*i, c+dc*i) for i in range(len(word))]
                    grid.update(zip(cells, word))
                    placed.append(dict(word=word, clue=clue, row=r, col=c, direction='down' if dr else 'across', cells=cells))
                    remaining.remove((word, clue))
                    progress = True
            if not progress:
                raise ValueError('Could not connect all words. Try more shared letters or a different word set.')
        minr, minc = min(r for r, c in grid), min(c for r, c in grid)
        height, width = max(r for r, c in grid)-minr+1, max(c for r, c in grid)-minc+1
        if max(height, width) > 25:
            raise ValueError('The grid is too large. Try fewer or shorter words.')
        starts = sorted({(p['row'], p['col']) for p in placed})
        for p in placed:
            p['number'] = starts.index((p['row'], p['col'])) + 1
            p['row'] -= minr
            p['col'] -= minc
            del p['cells']
        return dict(height=height, width=width, entries=placed)

    def publication_errors(self,puzzle,lexicon):
        from .crossword_tools import to_layout
        return analyze_layout(to_layout(puzzle),lexicon)['errors']

    def public(self, puzzle):
        entries = []
        for entry in puzzle['entries']:
            # The browser needs positions and clues, but not the answer words.
            visible_entry = {key: value for key, value in entry.items() if key != 'word'}
            visible_entry['length'] = len(entry['word'])
            entries.append(visible_entry)
        return {'height': puzzle['height'], 'width': puzzle['width'], 'entries': entries}

    def check(self, puzzle, answer, lexicon):
        if puzzle.get('ready') is False:
            return False, 'This draft still needs letters or clues. Finish it in the editor before publishing.'
        if not isinstance(answer, dict):
            return False, 'Fill in the white squares.'
        correct, total = 0, 0
        cells = {}
        for p in puzzle['entries']:
            for i, ch in enumerate(p['word']):
                r = p['row'] + (i if p['direction'] == 'down' else 0)
                c = p['col'] + (i if p['direction'] == 'across' else 0)
                cells[f'{r},{c}'] = ch
        for key, ch in cells.items():
            total += 1
            correct += normalize(answer.get(key, '')) == ch
        if correct == total:
            return True, 'Crossword complete! All the letters are correct.'
        return False, f'{correct} of {total} letters are correct. You can keep editing.'


class WordMaze(Game):
    key, label = 'maze', 'Word maze'

    def build(self, fields, lexicon):
        words = read_words(fields.get('words', ''), lexicon)
        if fields.get('maze_layout'):
            try:
                layout = json.loads(fields['maze_layout'])
            except (TypeError, ValueError):
                raise ValueError('The maze layout could not be read. Reopen the editor and try again.')
            return self.validate_layout(words, layout)
        try:
            size = int(fields.get('maze_size') or max(4, max(map(len,words))))
        except (TypeError, ValueError):
            raise ValueError('Choose a grid size from 4 to 10.')
        if not 4 <= size <= 10:
            raise ValueError('Choose a grid size from 4 to 10.')
        layout = populate_maze(' '.join(words), {'grid':[['']*size for _ in range(size)]}, lexicon)
        return self.validate_layout(words,layout)

    def validate_layout(self, words, layout):
        grid,mode,start,finish = read_layout(layout)
        empty = sum(letter == '' for row in grid for letter in row)
        if empty:
            raise ValueError(f'{empty} maze squares are empty. Fill them before saving.')
        placements = layout.get('placements')
        try:
            tiles = check_network(grid,words,placements,start,finish)
        except ValueError:
            placements,exhausted = place_words(grid,words,start,finish)
            if not placements:
                raise ValueError('The overlap search reached its limit.' if exhausted else 'No connected overlapping word network fits. Each word must read left-to-right or down and share a letter tile with another word.')
            tiles = check_network(grid,words,placements,start,finish)
        tiles = sorted(tiles)
        return dict(words=words,grid=grid,placements=placements,path=[],rules=RULES,
                    start=start or list(tiles[0]),finish=finish or list(tiles[-1]),endpoint_mode=mode)

    def public(self, puzzle):
        result = {key: value for key, value in puzzle.items() if key not in ('path','placements')}
        if puzzle.get('endpoint_mode') == 'hidden':
            result.pop('start', None)
            result.pop('finish', None)
        return result

    def check(self, puzzle, answer, lexicon):
        if puzzle.get('rules') == RULES:
            if not isinstance(answer,dict) or not isinstance(answer.get('selections'),list):
                return False, 'Select each whole word from its first letter to its last.'
            placements = [{'cells':cells} for cells in answer['selections']]
            marked = puzzle.get('endpoint_mode') != 'hidden'
            try:
                check_network(puzzle['grid'],puzzle['words'],placements,
                              puzzle.get('start') if marked else None,puzzle.get('finish') if marked else None)
            except ValueError as error:
                return False,str(error)
            return True,'Maze complete! All the straight words overlap in one connected network.'
        # Keep existing published trail puzzles playable until their authors republish.
        if not isinstance(answer, list) or len(answer) > 36:
            return False, 'Choose a path on the grid.'
        if not answer:
            return False, 'Choose a starting square.'
        if puzzle.get('endpoint_mode') != 'hidden':
            if answer[0] != list(puzzle['start']):
                return False, 'Begin at the marked start square.'
            if puzzle.get('finish') is not None and answer[-1] != list(puzzle['finish']):
                return False, 'Continue to the marked finish square.'
        try:
            letters = LetterGrid(puzzle['grid']).trace(answer)
        except ValueError as error:
            return False, str(error)
        solved = letters == ''.join(puzzle['words'])
        if solved:
            return True, 'Maze complete! You found a path through all the words.'
        return False, 'The path doesn’t spell all the words yet. Undo a step or start over to try another route.'
