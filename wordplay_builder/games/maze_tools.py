"""Straight-word placement and shared-letter network checks for word mazes."""
import random
import re

RULES = 'straight-overlap'


class SearchLimit(Exception):
    pass


def read_words(value, lexicon):
    words = [lexicon.require(word) for word in re.split(r'[\s,]+', value.strip()) if word]
    if not words:
        raise ValueError('No target words yet. Enter the words players should find before checking the board.')
    if not 2 <= len(words) <= 8:
        raise ValueError(f'There are {len(words)} target words. Use 2–8 words so each can overlap another.')
    if len(set(words)) != len(words):
        raise ValueError('Use different target words; a word cannot count as its own overlap.')
    count = sum(map(len, words))
    if not 4 <= count <= 36:
        raise ValueError(f'The target words use {count} letters. A maze needs 4–36 letters in total.')
    return words


def read_layout(layout):
    if not isinstance(layout, dict):
        raise ValueError('The maze needs a grid.')
    grid = layout.get('grid')
    if not isinstance(grid, list) or not 4 <= len(grid) <= 10:
        raise ValueError('Use a square grid from 4 × 4 to 10 × 10.')
    size = len(grid)
    if any(not isinstance(row, list) or len(row) != size for row in grid):
        raise ValueError('Every row must match the grid size.')
    if any(not isinstance(letter, str) or not re.fullmatch('[a-zA-Z]?', letter) for row in grid for letter in row):
        raise ValueError('Each square must be empty or contain one letter from A to Z.')
    grid = [[letter.lower() for letter in row] for row in grid]
    mode = layout.get('endpoint_mode', 'marked')
    if mode not in ('marked', 'hidden'):
        raise ValueError('Choose marked endpoints or let players find the endpoints.')
    start, finish = None, None
    if mode == 'marked':
        for name in ('start', 'finish'):
            cell = layout.get(name)
            if cell is not None and (not isinstance(cell, list) or len(cell) != 2 or any(type(v) is not int or not 0 <= v < size for v in cell)):
                raise ValueError(f'Choose a {name} tile inside the grid.')
        start, finish = layout.get('start'), layout.get('finish')
        if start is not None and start == finish:
            raise ValueError('Start and finish must be different tiles.')
    return grid, mode, start, finish


def straight_word(grid, cells):
    """Read exactly one across or down word. Turns, reversals, and wrapping fail."""
    if not isinstance(cells, list) or not 2 <= len(cells) <= len(grid):
        raise ValueError('Select a whole word, left-to-right or going down.')
    for cell in cells:
        if not isinstance(cell, list) or len(cell) != 2 or any(type(v) is not int or not 0 <= v < len(grid) for v in cell):
            raise ValueError('Choose word tiles inside the grid.')
    dr, dc = cells[1][0]-cells[0][0], cells[1][1]-cells[0][1]
    if (dr, dc) not in ((0,1), (1,0)) or any(cell != [cells[0][0]+dr*i, cells[0][1]+dc*i] for i,cell in enumerate(cells)):
        raise ValueError('Each word must run straight left-to-right or down, without turns or wrapping.')
    return ''.join(grid[r][c] for r,c in cells)


def occurrences(grid, word, fill=False):
    size = len(grid)
    result = []
    for r in range(size):
        for c in range(size):
            for dr,dc in ((0,1),(1,0)):
                if r+dr*(len(word)-1) >= size or c+dc*(len(word)-1) >= size:
                    continue
                cells = [[r+dr*i,c+dc*i] for i in range(len(word))]
                if all(grid[row][col] == letter or fill and grid[row][col] == '' for (row,col),letter in zip(cells,word)):
                    result.append({'word':word, 'cells':cells})
    return result


def check_network(grid, words, placements, start=None, finish=None):
    if not isinstance(placements, list) or len(placements) != len(words):
        raise ValueError('Select each target word once.')
    found, sets = [], []
    for placement in placements:
        if not isinstance(placement, dict):
            raise ValueError('Choose a complete straight word.')
        cells = placement.get('cells')
        word = straight_word(grid, cells)
        if placement.get('word',word) != word or word not in words or word in found:
            raise ValueError('Select each listed target word once, using its letters in order.')
        found.append(word)
        sets.append({tuple(cell) for cell in cells})
    reached = {0}
    while True:
        added = {i for i,cells in enumerate(sets) if i not in reached and any(cells & sets[j] for j in reached)}
        if not added:
            break
        reached |= added
    if len(reached) != len(sets):
        raise ValueError('Every word must overlap another by at least one letter tile, forming one connected network.')
    tiles = set().union(*sets)
    if any(cell is not None and tuple(cell) not in tiles for cell in (start,finish)):
        raise ValueError('The start and finish must both lie on the connected word network.')
    return tiles


def place_words(grid, words, start=None, finish=None, fill=False, limit=60000):
    """Backtrack over whole words, attaching each at any shared letter."""
    candidates = {word:occurrences(grid,word,fill) for word in words}
    if any(not values for values in candidates.values()):
        return None, False
    if fill:
        for values in candidates.values():
            random.SystemRandom().shuffle(values)
    root = max(words, key=len)
    visits = 0
    def search(remaining, selected, letters):
        nonlocal visits
        if not remaining:
            if all(cell is None or tuple(cell) in letters for cell in (start,finish)):
                return list(selected)
            return None
        # A bridge word may be later in the target list, so try any word that connects.
        options = [root] if not selected else sorted(remaining, key=lambda word:len(candidates[word]))
        for word in options:
            for placement in candidates[word]:
                visits += 1
                if visits > limit:
                    raise SearchLimit()
                proposed = {tuple(cell):letter for cell,letter in zip(placement['cells'],word)}
                if letters and not proposed.keys() & letters.keys():
                    continue
                if any(cell in letters and letters[cell] != letter for cell,letter in proposed.items()):
                    continue
                result = search([w for w in remaining if w != word], selected+[placement], letters | proposed)
                if result is not None:
                    return result
        return None
    try:
        return search(words, [], {}), False
    except SearchLimit:
        return None, True


def inspect_maze(value, layout, lexicon):
    grid, mode, start, finish = read_layout(layout)
    empty = sum(letter == '' for row in grid for letter in row)
    report = {'valid':False, 'empty_cells':empty, 'word_results':[], 'route':'missing', 'messages':[], 'placements':None}
    if empty:
        report['messages'].append(f'The board is completely empty ({empty} squares).' if empty == len(grid)**2 else f'{empty} squares are empty. Fill them before saving.')
    try:
        words = read_words(value,lexicon)
    except ValueError as error:
        report['messages'] += [str(error), 'Word coverage and overlaps cannot be checked until the target words are valid.']
        return report
    candidates = {word:occurrences(grid,word) for word in words}
    report['word_results'] = [{'word':word,'status':'present' if candidates[word] else 'missing'} for word in words]
    missing = [word.upper() for word in words if not candidates[word]]
    report['messages'].append('Missing straight words: '+', '.join(missing)+'. Words must read left-to-right or down.' if missing else 'All target words were found left-to-right or down.')
    placements = layout.get('placements')
    try:
        check_network(grid,words,placements,start,finish)
        exhausted = False
    except ValueError:
        placements, exhausted = place_words(grid,words,start,finish)
    report['route'] = 'connected' if placements else 'unknown' if exhausted else 'missing'
    report['placements'] = placements
    if placements:
        report['messages'].append('Every word overlaps another at a shared letter tile. All words form one connected network' + (' containing the start and finish.' if mode == 'marked' else '.'))
    elif exhausted:
        report['messages'].append('The overlap search reached its limit. Try fewer words or a less repetitive layout; this result is unconfirmed.')
    else:
        report['messages'].append('No connected overlapping word network fits' + (' the chosen start and finish.' if mode == 'marked' and (start is not None or finish is not None) else ' this board.') + ' Touching side by side does not count as an overlap.')
    report['valid'] = bool(placements) and not empty
    return report


def populate_maze(value,layout,lexicon):
    words = read_words(value,lexicon)
    grid,mode,start,finish = read_layout(layout)
    too_long = [word.upper() for word in words if len(word) > len(grid)]
    if too_long:
        raise ValueError('These words cannot fit in a straight line on this grid: '+', '.join(too_long)+'. Choose a larger grid.')
    placements, exhausted = place_words(grid,words,start,finish,fill=True)
    if placements is None:
        detail = 'The placement search reached its limit.' if exhausted else 'The words cannot form a connected overlapping layout with these letters and endpoints.'
        raise ValueError(detail+' Your board was kept. Try words with shared letters, clear conflicting tiles, or move the endpoints.')
    for placement in placements:
        for (r,c),letter in zip(placement['cells'],placement['word']):
            grid[r][c] = letter
    rng = random.SystemRandom()
    grid = [[letter or rng.choice('eeeeaaaaiiiooonnrrttslcdmup') for letter in row] for row in grid]
    tiles = sorted(check_network(grid,words,placements,start,finish))
    return {'grid':grid,'placements':placements,'path':[], 'rules':RULES, 'endpoint_mode':mode,
            'start':start or list(tiles[0]),'finish':finish or list(tiles[-1])}
