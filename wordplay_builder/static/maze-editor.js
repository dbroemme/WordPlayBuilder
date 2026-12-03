'use strict';
const mazeEditor = document.querySelector('#maze-editor');
if (mazeEditor) {
  const form = mazeEditor.closest('form');
  const wordField = mazeEditor.querySelector('[name="words"]');
  const sizeField = document.querySelector('#maze-size');
  const layoutField = document.querySelector('#maze-layout');
  const wordPicker = document.querySelector('#maze-word');
  const directionPicker = document.querySelector('#maze-direction');
  const endpointField = document.querySelector('#maze-endpoint-mode');
  const board = document.querySelector('#maze-author-grid');
  const status = document.querySelector('#maze-path-status');
  const message = document.querySelector('#maze-validation');
  let grid = [];
  let placements = [];
  let start = null;
  let finish = null;
  let endpointMode = 'marked';
  let mode = 'place';
  let revision = 0;
  let busy = false;
  let initialized = false;
  const history = [];
  const words = () => wordField.value.trim().toLowerCase().split(/[\s,]+/).filter(Boolean);
  const layout = () => ({grid,placements,path:[],start,finish,endpoint_mode:endpointMode,rules:'straight-overlap'});
  const remember = () => {history.push(JSON.stringify(layout())); if (history.length > 50) history.shift();};
  const tell = (text,valid=false) => {message.textContent = text; message.className = valid ? 'success' : 'notice';};
  const randomLetter = () => {
    const values = new Uint32Array(1);
    crypto.getRandomValues(values);
    const alphabet = 'eeeeaaaaiiiooonnrrttslcdmup';
    return alphabet[values[0] % alphabet.length];
  };
  const sync = () => {
    revision += 1;
    layoutField.value = JSON.stringify(layout());
    if (initialized) form.dispatchEvent(new Event('author-change',{bubbles:true}));
    message.replaceChildren();
    message.className = '';
    status.textContent = `${placements.length} word placements. Shared tiles connect the words; side-by-side tiles do not count as an overlap.`;
    const location = cell => cell ? `row ${cell[0]+1}, column ${cell[1]+1}` : 'not chosen';
    document.querySelector('#maze-endpoint-status').textContent = endpointMode === 'hidden'
      ? 'Players find the word network without endpoint markers.'
      : `Start: ${location(start)}. Finish: ${location(finish)}. Both must lie on the word network.`;
    document.querySelector('#maze-path-undo').disabled = !history.length;
    document.querySelector('#maze-path-clear').disabled = !placements.length && !start && !finish;
    const selected = wordPicker.value;
    wordPicker.replaceChildren();
    for (const word of [...new Set(words())]) {
      const option = document.createElement('option');
      option.value = word;
      option.textContent = word.toUpperCase() + (placements.some(entry => entry.word === word) ? ' (placed)' : '');
      wordPicker.append(option);
    }
    if ([...wordPicker.options].some(option => option.value === selected)) wordPicker.value = selected;
  };
  const setMode = value => {
    mode = value;
    board.dataset.mode = value;
    for (const name of ['place','letters','start','finish']) {
      document.querySelector('#maze-'+name).setAttribute('aria-pressed',String(name === value));
    }
    document.querySelector('#maze-editor-help').textContent = value === 'start' ? 'Click the designated start tile.'
      : value === 'finish' ? 'Click the designated finish tile.'
      : value === 'letters' ? 'Type one letter in any square. Arrow keys move between squares. Validate again after editing.'
      : 'Choose a word and direction, then click its first tile. Words must overlap at matching letters anywhere in the word.';
  };
  const draw = () => {
    board.replaceChildren();
    board.style.setProperty('--cols',grid.length);
    const controls = new Map();
    grid.forEach((row,r) => row.forEach((letter,c) => {
      const memberships = placements.map((entry,index) => entry.cells.some(cell => cell[0] === r && cell[1] === c) ? index+1 : null).filter(Boolean);
      const wrapper = document.createElement('div');
      wrapper.className = 'author-cell' + (memberships.length ? ' on-path' : '');
      const marker = document.createElement('span');
      marker.className = 'path-marker';
      const isStart = endpointMode === 'marked' && start?.[0] === r && start?.[1] === c;
      const isFinish = endpointMode === 'marked' && finish?.[0] === r && finish?.[1] === c;
      marker.textContent = [isStart ? 'S' : isFinish ? 'F' : '',memberships.join(',')].filter(Boolean).join(' ');
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = letter.toUpperCase() || '·';
      button.setAttribute('aria-label',`Row ${r+1}, column ${c+1}, ${letter || 'empty'}${isStart ? ', start' : isFinish ? ', finish' : ''}`);
      button.setAttribute('aria-pressed',String(Boolean(memberships.length)));
      button.addEventListener('click', () => {
        if (mode === 'start' || mode === 'finish') {
          remember();
          if (mode === 'start') start = [r,c]; else finish = [r,c];
          draw();
          return;
        }
        const word = wordPicker.value;
        if (!/^[a-z]{2,20}$/.test(word)) return tell('Enter target words, then choose a word to place.');
        const down = directionPicker.value === 'down';
        const cells = Array.from({length:word.length},(_,i) => [r+(down ? i : 0),c+(down ? 0 : i)]);
        if (cells.some(([row,col]) => row >= grid.length || col >= grid.length)) return tell(`${word.toUpperCase()} does not fit straight in that direction from this tile.`);
        if (cells.some(([row,col],i) => grid[row][col] && grid[row][col] !== word[i])) return tell('A letter conflicts with this word. Choose another position, or edit the conflicting letter first.');
        remember();
        cells.forEach(([row,col],i) => {grid[row][col] = word[i];});
        placements = placements.filter(entry => entry.word !== word);
        placements.push({word,cells});
        draw();
      });
      const input = document.createElement('input');
      input.maxLength = 1;
      input.autocomplete = 'off';
      input.spellcheck = false;
      input.value = letter.toUpperCase();
      input.setAttribute('aria-label',`Letter at row ${r+1}, column ${c+1}`);
      input.addEventListener('input', () => {
        input.value = input.value.replace(/[^a-z]/gi,'').toUpperCase();
        grid[r][c] = input.value.toLowerCase();
        button.textContent = input.value || '·';
        sync();
      });
      wrapper.addEventListener('keydown',event => {
        const move = {ArrowUp:[-1,0],ArrowDown:[1,0],ArrowLeft:[0,-1],ArrowRight:[0,1]}[event.key];
        const next = move && controls.get(`${r+move[0]},${c+move[1]}`);
        if (next) {event.preventDefault(); next[mode === 'letters' ? 'input' : 'button'].focus();}
      });
      wrapper.append(marker,button,input);
      controls.set(`${r},${c}`,{button,input});
      board.append(wrapper);
    }));
    sync();
  };
  const newGrid = () => {
    grid = Array.from({length:Number(sizeField.value)},() => Array(Number(sizeField.value)).fill(''));
    placements = [];
    start = null;
    finish = null;
    history.length = 0;
    setMode('place');
    draw();
  };
  const runTool = async (action='analyze',replacement=null) => {
    if (busy) return null;
    if (!replacement && grid.length !== Number(sizeField.value)) {tell('Apply the selected grid size first, or choose the current size again.'); return null;}
    const currentRevision = revision;
    busy = true;
    const buttons = ['#maze-validate','#maze-populate','#maze-generate'];
    buttons.forEach(selector => {document.querySelector(selector).disabled = true;});
    tell(action === 'populate' ? 'Trying straight overlapping word placements…' : 'Checking straight words and shared-letter connections…');
    try {
      const response = await fetch('/studio/maze/tools', {
        method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':document.querySelector('meta[name="csrf-token"]').content},
        body:JSON.stringify({action,words:wordField.value,layout:replacement || layout()})
      });
      if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('Session expired');
      const report = await response.json();
      if (currentRevision !== revision) {tell('The board changed during the check. Please check it again.'); return null;}
      if (report.layout || report.placements) {
        remember();
        if (report.layout) {
          grid = report.layout.grid;
          start = report.layout.start;
          finish = report.layout.finish;
        }
        placements = report.layout?.placements || report.placements;
        if (!start || !finish) {
          const tiles = placements.flatMap(entry => entry.cells).sort((a,b) => a[0]-b[0] || a[1]-b[1]);
          start = start || tiles[0];
          finish = finish || tiles.at(-1);
        }
        setMode('place');
        draw();
      }
      message.replaceChildren();
      message.className = report.valid ? 'success' : 'notice';
      for (const text of report.messages || []) {
        const paragraph = document.createElement('p'); paragraph.textContent = text; message.append(paragraph);
      }
      if (report.word_results?.length) {
        const list = document.createElement('ul');
        for (const item of report.word_results) {
          const row = document.createElement('li');
          row.textContent = `${item.word.toUpperCase()}: ${item.status === 'present' ? 'found straight, right or down' : 'not found as a straight word'}`;
          list.append(row);
        }
        message.append(list);
      }
      return report;
    } catch {
      tell('The maze could not be checked. Refresh to sign in again if needed. Your board has been kept.');
      return null;
    } finally {
      busy = false;
      buttons.forEach(selector => {document.querySelector(selector).disabled = false;});
    }
  };
  for (const name of ['place','letters','start','finish']) document.querySelector('#maze-'+name).addEventListener('click',() => setMode(name));
  endpointField.addEventListener('change', () => {
    endpointMode = endpointField.value;
    for (const name of ['start','finish']) document.querySelector('#maze-'+name).disabled = endpointMode === 'hidden';
    setMode('place'); draw();
  });
  document.querySelector('#maze-blank').addEventListener('click',newGrid);
  document.querySelector('#maze-path-undo').addEventListener('click', () => {
    if (!history.length) return;
    const saved = JSON.parse(history.pop());
    grid = saved.grid; placements = saved.placements; start = saved.start; finish = saved.finish;
    draw();
  });
  document.querySelector('#maze-path-clear').addEventListener('click', () => {remember(); placements = []; start = null; finish = null; draw();});
  document.querySelector('#maze-fill').addEventListener('click', () => {remember(); grid = grid.map(row => row.map(letter => letter || randomLetter())); draw();});
  document.querySelector('#maze-populate').addEventListener('click',() => runTool('populate'));
  document.querySelector('#maze-generate').addEventListener('click',() => {
    const size = Number(sizeField.value);
    runTool('populate',{grid:Array.from({length:size},() => Array(size).fill('')),placements:[],endpoint_mode:endpointMode,start,finish});
  });
  document.querySelector('#maze-validate').addEventListener('click',() => runTool());
  wordField.addEventListener('input',sync);
  sizeField.addEventListener('change',() => {sync(); if (grid.length !== Number(sizeField.value)) tell('Apply this size with New blank grid or Generate a layout.');});
  form.addEventListener('submit',async event => {
    if (document.querySelector('#kind').value !== 'maze') return;
    event.preventDefault();
    const report = await runTool();
    if (report?.valid) {form.dataset.saving = 'true'; HTMLFormElement.prototype.submit.call(form);}
    else message.scrollIntoView({block:'nearest'});
  });
  try {
    const saved = JSON.parse(layoutField.value || 'null');
    if (!saved || !Array.isArray(saved.grid) || saved.grid.length < 4 || saved.grid.length > 10 || saved.grid.some(row => !Array.isArray(row) || row.length !== saved.grid.length || row.some(letter => typeof letter !== 'string' || !/^[a-zA-Z]?$/.test(letter)))) throw new Error('No valid grid');
    grid = saved.grid.map(row => row.map(letter => letter.toLowerCase()));
    endpointMode = saved.endpoint_mode === 'hidden' ? 'hidden' : 'marked';
    endpointField.value = endpointMode;
    const validCell = cell => Array.isArray(cell) && cell.length === 2 && cell.every(v => Number.isInteger(v) && v >= 0 && v < grid.length);
    start = validCell(saved.start) ? saved.start : null;
    finish = validCell(saved.finish) ? saved.finish : null;
    placements = Array.isArray(saved.placements) ? saved.placements.filter(entry => entry && typeof entry.word === 'string' && Array.isArray(entry.cells) && entry.cells.every(validCell)) : [];
    for (const name of ['start','finish']) document.querySelector('#maze-'+name).disabled = endpointMode === 'hidden';
    setMode('place'); draw();
    if (saved.rules !== 'straight-overlap') tell('This older draft uses trail rules. Validate or regenerate it to use straight overlapping words. Its published edition is unchanged.');
  } catch {newGrid();}
  initialized = true;
}
