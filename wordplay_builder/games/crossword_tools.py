"""Read a crossword board and derive its numbered across and down entries."""
import re


def to_layout(puzzle):
    if 'grid' in puzzle:
        return {'grid':puzzle['grid'], 'clues':puzzle.get('clues',{})}
    grid = [[None]*puzzle['width'] for _ in range(puzzle['height'])]
    clues = {}
    for entry in puzzle['entries']:
        key = f"{entry['direction']}:{entry['row']}:{entry['col']}"
        clues[key] = entry['clue']
        for index,letter in enumerate(entry['word']):
            row = entry['row'] + (index if entry['direction'] == 'down' else 0)
            col = entry['col'] + (index if entry['direction'] == 'across' else 0)
            grid[row][col] = letter
    # Old generated puzzles can be only two rows or columns wide.
    for row in grid:
        row.extend([None]*max(0,3-len(row)))
    while len(grid) < 3:
        grid.append([None]*len(grid[0]))
    return {'grid':grid, 'clues':clues}


def read_layout(layout):
    if not isinstance(layout,dict):
        raise ValueError('The crossword needs a board and clues.')
    grid = layout.get('grid')
    if not isinstance(grid,list) or not 3 <= len(grid) <= 25:
        raise ValueError('Choose a board with 3–25 rows.')
    if not isinstance(grid[0],list) or not 3 <= len(grid[0]) <= 25:
        raise ValueError('Choose a board with 3–25 columns.')
    width = len(grid[0])
    if any(not isinstance(row,list) or len(row) != width for row in grid):
        raise ValueError('Every row must have the same number of squares.')
    if any(cell is not None and (not isinstance(cell,str) or not re.fullmatch('[a-zA-Z]?',cell)) for row in grid for cell in row):
        raise ValueError('Each square must be blocked, empty, or contain one letter from A to Z.')
    clues = layout.get('clues',{})
    if not isinstance(clues,dict) or len(clues) > 1250 or any(not isinstance(key,str) or len(key)>30 or not isinstance(value,str) or len(value)>200 for key,value in clues.items()):
        raise ValueError('Clues must be text of up to 200 characters each.')
    return [[cell.lower() if cell is not None else None for cell in row] for row in grid], clues


def analyze_layout(layout,lexicon):
    grid,clues = read_layout(layout)
    height,width = len(grid),len(grid[0])
    slots = []
    for row in range(height):
        for col in range(width):
            if grid[row][col] is None:
                continue
            for direction,dr,dc in (('across',0,1),('down',1,0)):
                previous_row,previous_col = row-dr,col-dc
                if previous_row >= 0 and previous_col >= 0 and grid[previous_row][previous_col] is not None:
                    continue
                cells = []
                r,c = row,col
                while r < height and c < width and grid[r][c] is not None:
                    cells.append([r,c]); r += dr; c += dc
                if len(cells) < 2:
                    continue
                key = f'{direction}:{row}:{col}'
                word = ''.join(grid[r][c] or '?' for r,c in cells)
                clue = clues.get(key,'').strip()
                status = 'incomplete' if '?' in word else 'valid' if word in lexicon and len(word) <= 20 else 'unknown'
                slots.append(dict(key=key,row=row,col=col,direction=direction,length=len(cells),word=word,clue=clue,status=status,cells=cells))
    starts = sorted({(slot['row'],slot['col']) for slot in slots})
    numbers = {cell:index+1 for index,cell in enumerate(starts)}
    for slot in slots:
        slot['number'] = numbers[(slot['row'],slot['col'])]
    open_cells = {(r,c) for r in range(height) for c in range(width) if grid[r][c] is not None}
    covered = {tuple(cell) for slot in slots for cell in slot['cells']}
    errors = []
    if not slots:
        errors.append('Add at least one across or down word of two or more letters.')
    isolated = open_cells-covered
    if isolated:
        errors.append(f'{len(isolated)} open square(s) do not belong to a word of at least two letters. Join them to a word or block them.')
    reached = set()
    if open_cells:
        pending = [next(iter(open_cells))]
        while pending:
            cell = pending.pop()
            if cell in reached:
                continue
            reached.add(cell)
            r,c = cell
            pending.extend(neighbor for neighbor in ((r+1,c),(r-1,c),(r,c+1),(r,c-1)) if neighbor in open_cells and neighbor not in reached)
        if reached != open_cells:
            errors.append('The open squares form separate islands. Connect the board before publishing.')
    for slot in slots:
        label = f"{slot['number']} {slot['direction']}"
        if slot['status'] == 'incomplete':
            errors.append(f'{label}: fill the remaining letters.')
        elif slot['status'] == 'unknown':
            errors.append(f"{label}: {slot['word'].upper()} is not a supported dictionary word (2–20 letters).")
        if not slot['clue']:
            errors.append(f'{label}: write a clue.')
    entries = [{key:slot[key] for key in ('row','col','direction','word','clue','number')} for slot in slots]
    draft = dict(grid=grid,clues=clues,height=height,width=width,entries=entries,ready=not errors)
    return {'valid':not errors,'errors':errors,'slots':slots,'open_cells':len(open_cells),'draft':draft}
