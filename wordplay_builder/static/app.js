'use strict';
const kindPicker = document.querySelector('#kind');
if (kindPicker) {
  const toggle = () => document.querySelectorAll('[data-editor]').forEach(el => {
    el.hidden = el.dataset.editor !== kindPicker.value;
    el.querySelectorAll('input,textarea,select').forEach(input => { input.disabled = el.hidden; });
  });
  kindPicker.addEventListener('change', toggle); toggle();
  document.querySelectorAll('.example').forEach(button => button.addEventListener('click', () => {
    const examples = {
      crossword: {entries: 'CAT | A pet that purrs\nCAR | A vehicle\nART | Painting or sculpture'},
      ladder: {start: 'cold', end: 'warm', limit: 5},
      maze: {words: 'cat car art'}
    };
    for (const [key, value] of Object.entries(examples[button.dataset.example])) {
      const field = document.querySelector(`[name="${key}"]`);
      field.value = value;
      field.dispatchEvent(new Event('input', {bubbles: true}));
    }
  }));
}
const game = document.querySelector('#game');
if (game) {
  const puzzle = JSON.parse(game.dataset.puzzle);
  const kind = game.dataset.kind;
  const result = document.querySelector('#result');
  let path = [];
  let direction = 'across';
  const inputs = new Map();
  const mazeButtons = new Map();
  const show = (text, solved = false) => {
    result.textContent = text;
    result.className = solved ? 'success' : 'notice';
  };
  if (kind === 'crossword') {
    const grid = document.querySelector('#crossword-grid');
    grid.style.setProperty('--cols', puzzle.width);
    const cells = new Map();
    for (const entry of puzzle.entries) {
      for (let i = 0; i < entry.length; i++) {
        const r = entry.row + (entry.direction === 'down' ? i : 0);
        const c = entry.col + (entry.direction === 'across' ? i : 0);
        const key = `${r},${c}`;
        if (!cells.has(key)) cells.set(key, {});
        if (i === 0) cells.get(key).number = entry.number;
      }
    }
    for (let r = 0; r < puzzle.height; r++) {
      for (let c = 0; c < puzzle.width; c++) {
        const key = `${r},${c}`;
        const wrapper = document.createElement('div');
        wrapper.className = cells.has(key) ? 'cell' : 'cell blocked';
        if (cells.has(key)) {
          const input = document.createElement('input');
          input.maxLength = 1; input.autocomplete = 'off'; input.spellcheck = false;
          input.setAttribute('aria-label', `Row ${r+1}, column ${c+1}${cells.get(key).number ? ', clue '+cells.get(key).number : ''}`);
          input.addEventListener('input', () => {
            input.value = input.value.replace(/[^a-z]/gi, '').toUpperCase();
            if (input.value) inputs.get(`${r+(direction === 'down' ? 1 : 0)},${c+(direction === 'across' ? 1 : 0)}`)?.focus();
          });
          input.addEventListener('keydown', event => {
            const moves = {ArrowUp:[-1,0], ArrowDown:[1,0], ArrowLeft:[0,-1], ArrowRight:[0,1]};
            if (moves[event.key]) {
              event.preventDefault(); const [dr,dc] = moves[event.key];
              direction = dr ? 'down' : 'across'; inputs.get(`${r+dr},${c+dc}`)?.focus();
            } else if (event.key === 'Backspace' && !input.value) {
              inputs.get(`${r-(direction === 'down' ? 1 : 0)},${c-(direction === 'across' ? 1 : 0)}`)?.focus();
            }
          });
          if (cells.get(key).number) {
            const label = document.createElement('span'); label.textContent = cells.get(key).number; wrapper.append(label);
          }
          wrapper.append(input); inputs.set(key, input);
        }
        grid.append(wrapper);
      }
    }
    document.querySelectorAll('.clue').forEach(button => button.addEventListener('click', () => {
      direction = button.dataset.direction; inputs.get(`${button.dataset.row},${button.dataset.col}`)?.focus();
    }));
  }
  const updateMaze = () => {
    for (const [key, button] of mazeButtons) {
      const index = path.findIndex(cell => cell.join(',') === key);
      button.classList.toggle('selected', index !== -1);
      button.classList.toggle('current', index === path.length-1 && index !== -1);
      button.setAttribute('aria-pressed', String(index !== -1));
    }
    const letters = path.map(([r,c]) => puzzle.grid[r][c]).join('').toUpperCase();
    document.querySelector('#maze-progress').textContent = letters ? `Your trail: ${letters} (${path.length}/${puzzle.words.join('').length})` : puzzle.endpoint_mode === 'hidden' ? 'Choose any square to start your route.' : 'Choose the starred square to start.';
  };
  if (kind === 'maze' && puzzle.rules !== 'straight-overlap') {
    const grid = document.querySelector('#maze-grid');
    grid.style.setProperty('--cols', puzzle.grid.length);
    puzzle.grid.forEach((row, r) => row.forEach((letter, c) => {
      const button = document.createElement('button'); button.type = 'button';
      const start = puzzle.start && r === puzzle.start[0] && c === puzzle.start[1];
      const finish = puzzle.finish && r === puzzle.finish[0] && c === puzzle.finish[1];
      button.textContent = letter.toUpperCase();
      button.className = 'maze-cell' + (start ? ' start' : '') + (finish ? ' finish' : '');
      button.setAttribute('aria-label', `${letter.toUpperCase()}, row ${r+1}, column ${c+1}${start ? ', start' : finish ? ', finish' : ''}`);
      button.addEventListener('click', () => {
        if (!path.length && puzzle.endpoint_mode !== 'hidden' && !start) return show('Begin at the square marked with a star.');
        const last = path.at(-1);
        if (last && last[0] === r && last[1] === c) { path.pop(); updateMaze(); return; }
        if (path.some(cell => cell[0] === r && cell[1] === c)) return show('Use each square once. Undo to retrace your steps.');
        if (last && Math.abs(last[0]-r)+Math.abs(last[1]-c) !== 1) return show('Move to a neighboring square: up, down, left, or right.');
        path.push([r,c]); updateMaze(); result.textContent = ''; result.className = '';
      });
      mazeButtons.set(`${r},${c}`, button); grid.append(button);
    }));
    document.querySelector('#undo').addEventListener('click', () => {path.pop(); updateMaze();});
  }
  let wordSelections = [];
  let firstTile = null;
  const resetWordMaze = () => {wordSelections = []; firstTile = null; renderWordSelections();};
  const renderWordSelections = () => {
    for (const [key,button] of mazeButtons) {
      const selected = wordSelections.some(item => item.cells.some(cell => cell.join(',') === key));
      button.classList.toggle('selected', selected);
      button.classList.toggle('current', firstTile?.join(',') === key);
      button.setAttribute('aria-pressed',String(selected));
    }
    const progress = document.querySelector('#maze-progress');
    progress.replaceChildren();
    const summary = document.createElement('p');
    summary.textContent = `${wordSelections.length} of ${puzzle.words.length} words selected. ` + (firstTile ? 'Now click the last letter to the right or below.' : 'Click the first and last tile of a word.');
    progress.append(summary);
    for (const item of wordSelections) {
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'secondary';
      remove.textContent = `Remove ${item.word.toUpperCase()}`;
      remove.addEventListener('click', () => {wordSelections = wordSelections.filter(entry => entry !== item); renderWordSelections();});
      progress.append(remove);
    }
  };
  if (kind === 'maze' && puzzle.rules === 'straight-overlap') {
    const board = document.querySelector('#maze-grid');
    board.style.setProperty('--cols',puzzle.grid.length);
    puzzle.grid.forEach((row,r) => row.forEach((letter,c) => {
      const button = document.createElement('button');
      const start = puzzle.start?.[0] === r && puzzle.start?.[1] === c;
      const finish = puzzle.finish?.[0] === r && puzzle.finish?.[1] === c;
      button.type = 'button';
      button.textContent = letter.toUpperCase();
      button.className = 'maze-cell' + (start ? ' start' : '') + (finish ? ' finish' : '');
      button.setAttribute('aria-label',`${letter.toUpperCase()}, row ${r+1}, column ${c+1}${start ? ', start' : finish ? ', finish' : ''}`);
      button.addEventListener('click', () => {
        if (!firstTile) {firstTile = [r,c]; renderWordSelections(); return;}
        const [sr,sc] = firstTile;
        firstTile = null;
        if (!(sr === r && c > sc || sc === c && r > sr)) {renderWordSelections(); show('Choose a whole word left-to-right or going down.'); return;}
        const length = r-sr+c-sc+1;
        const cells = Array.from({length},(_,i) => [sr+(r>sr ? i : 0),sc+(c>sc ? i : 0)]);
        const word = cells.map(([rr,cc]) => puzzle.grid[rr][cc]).join('');
        if (!puzzle.words.includes(word)) {renderWordSelections(); show('Those tiles do not spell a listed target word.'); return;}
        if (wordSelections.some(item => item.word === word)) {renderWordSelections(); show('That word is already selected. Remove it first to choose a different occurrence.'); return;}
        wordSelections.push({word,cells});
        renderWordSelections();
        result.textContent = '';
        result.className = '';
      });
      mazeButtons.set(`${r},${c}`,button);
      board.append(button);
    }));
    document.querySelector('#undo').addEventListener('click', () => {firstTile = null; wordSelections.pop(); renderWordSelections();});
    renderWordSelections();
  }
  document.querySelector('#reset').addEventListener('click', () => {
    result.textContent = ''; result.className = '';
    if (kind === 'crossword') {inputs.forEach(input => { input.value = ''; }); inputs.values().next().value?.focus();}
    if (kind === 'maze' && puzzle.rules !== 'straight-overlap') {path = []; updateMaze();}
    if (kind === 'ladder') document.querySelector('#ladder-answer').value = puzzle.start + '\n';
  });
  document.querySelector('#check').addEventListener('click', async event => {
    const button = event.currentTarget; button.disabled = true;
    let answer;
    if (kind === 'ladder') {
      answer = document.querySelector('#ladder-answer').value;
    } else if (kind === 'maze') {
      answer = puzzle.rules === 'straight-overlap' ? {selections:wordSelections.map(item => item.cells)} : path;
    } else {
      answer = Object.fromEntries([...inputs].map(([key, input]) => [key, input.value]));
    }
    try {
      const response = await fetch(`/puzzles/${game.dataset.id}/check`, {
        method: 'POST', headers: {'Content-Type':'application/json', 'X-CSRF-Token':document.querySelector('meta[name="csrf-token"]').content},
        body: JSON.stringify({answer, preview:game.dataset.preview === 'true', version:Number(game.dataset.version)})
      });
      const data = await response.json();
      show(data.message || 'Could not check this answer. Refresh and try again.', data.solved);
    } catch {show('Could not check this answer. Please refresh and try again.');}
    finally {button.disabled = false;}
  });
}
