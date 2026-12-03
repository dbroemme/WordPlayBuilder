'use strict';
const crosswordEditor = document.querySelector('#crossword-editor');
if (crosswordEditor) {
  const form = crosswordEditor.closest('form');
  const board = document.querySelector('#crossword-author-grid');
  const layoutField = document.querySelector('#crossword-layout');
  const rowField = document.querySelector('#crossword-rows');
  const colField = document.querySelector('#crossword-cols');
  const validation = document.querySelector('#crossword-validation');
  const clueCount = document.querySelector('#crossword-clue-count');
  const controls = new Map();
  const undo = [];
  const redo = [];
  let grid = Array.from({length:7},() => Array(7).fill(''));
  let clues = {};
  let slots = [];
  let active = [0,0];
  let direction = 'across';
  let revision = 0;
  let busy = false;
  let checkedSlots = new Map();
  const snapshot = () => JSON.stringify({grid,clues});
  const remember = () => {undo.push(snapshot()); if (undo.length > 100) undo.shift(); redo.length = 0;};
  const countClues = () => {
    const written = slots.filter(slot => (clues[slot.key] || '').trim()).length;
    clueCount.textContent = `${written} of ${slots.length} clues written`;
  };
  const sync = (changed=true) => {
    layoutField.value = snapshot();
    revision += 1;
    countClues();
    document.querySelector('#crossword-undo').disabled = !undo.length;
    document.querySelector('#crossword-redo').disabled = !redo.length;
    if (changed) {
      checkedSlots.clear();
      validation.replaceChildren(); validation.className = '';
      form.dispatchEvent(new Event('author-change',{bubbles:true}));
    }
  };
  const scan = () => {
    slots = [];
    for (let r=0; r<grid.length; r++) {
      for (let c=0; c<grid[0].length; c++) {
        if (grid[r][c] === null) continue;
        for (const [dir,dr,dc] of [['across',0,1],['down',1,0]]) {
          if (r-dr >= 0 && c-dc >= 0 && grid[r-dr][c-dc] !== null) continue;
          const cells = [];
          let row=r,col=c;
          while (row < grid.length && col < grid[0].length && grid[row][col] !== null) {
            cells.push([row,col]); row += dr; col += dc;
          }
          if (cells.length < 2) continue;
          slots.push({key:`${dir}:${r}:${c}`,row:r,col:c,direction:dir,cells,length:cells.length,
            word:cells.map(([row,col]) => grid[row][col] || '?').join('')});
        }
      }
    }
    const starts = [...new Set(slots.map(slot => `${slot.row},${slot.col}`))].sort((a,b) => {
      const [ar,ac] = a.split(',').map(Number),[br,bc] = b.split(',').map(Number);
      return ar-br || ac-bc;
    });
    for (const slot of slots) slot.number = starts.indexOf(`${slot.row},${slot.col}`)+1;
  };
  const activeSlot = () => slots.find(slot => slot.direction === direction && slot.cells.some(([r,c]) => r === active[0] && c === active[1]));
  const highlight = () => {
    const entry = activeSlot();
    const keys = new Set(entry?.cells.map(cell => cell.join(',')) || []);
    for (const [key,control] of controls) {
      control.wrapper.classList.toggle('in-word',keys.has(key));
      control.wrapper.classList.toggle('active-square',key === active.join(','));
      control.input.tabIndex = key === active.join(',') ? 0 : -1;
    }
    for (const element of document.querySelectorAll('.crossword-clue-row')) element.classList.toggle('active-clue',element.dataset.key === entry?.key);
    document.querySelector('#crossword-position').textContent = `Row ${active[0]+1}, column ${active[1]+1} · ${direction}`;
    document.querySelector('#crossword-active-word').textContent = entry ? `${entry.number} ${entry.direction}: ${entry.word.replaceAll('?','_').toUpperCase()} (${entry.length})` : grid[active[0]][active[1]] === null ? 'Blocked square. Double-click or use Toggle block to open it.' : 'This square needs a neighboring open square to form a word.';
  };
  const focusCell = (r,c,dir=direction) => {
    active = [r,c]; direction = dir;
    const control = controls.get(`${r},${c}`);
    control?.input.focus();
    if (control?.input.tagName === 'INPUT') control.input.select();
    highlight();
  };
  const renderClues = () => {
    for (const dir of ['across','down']) {
      const list = document.querySelector('#crossword-'+dir);
      const scroll = list.scrollTop;
      list.replaceChildren();
      const entries = slots.filter(slot => slot.direction === dir);
      if (!entries.length) {
        const empty = document.createElement('p'); empty.className = 'hint'; empty.textContent = `No ${dir} entries yet. Open a run of at least two squares.`; list.append(empty);
      }
      for (const slot of entries) {
        const row = document.createElement('div'); row.className = 'crossword-clue-row'; row.dataset.key = slot.key;
        const jump = document.createElement('button'); jump.type = 'button'; jump.className = 'crossword-clue-jump';
        jump.textContent = `${slot.number}. ${slot.word.replaceAll('?','_').toUpperCase()} (${slot.length})`;
        jump.setAttribute('aria-label',`Go to ${slot.number} ${dir}`);
        jump.addEventListener('click',() => focusCell(slot.row,slot.col,dir));
        const input = document.createElement('textarea'); input.rows = 2; input.maxLength = 200;
        input.value = clues[slot.key] || ''; input.placeholder = 'Write a clue…';
        input.setAttribute('aria-label',`${slot.number} ${dir} clue`);
        let captured = false;
        input.addEventListener('focus',() => {captured = false; active = [slot.row,slot.col]; direction = dir; highlight();});
        input.addEventListener('input',() => {if (!captured) {remember(); captured = true;} clues[slot.key] = input.value; sync();});
        const note = document.createElement('small'); note.className = 'crossword-clue-note';
        const checked = checkedSlots.get(slot.key);
        note.textContent = slot.word.includes('?') ? 'Needs letters' : checked?.status === 'unknown' ? 'Not in the local dictionary' : checked?.status === 'valid' ? 'Dictionary word' : 'Check puzzle to verify this word';
        if (checked?.status === 'unknown') row.classList.add('invalid-clue');
        row.append(jump,input,note); list.append(row);
      }
      list.scrollTop = scroll;
    }
    countClues(); highlight();
  };
  const move = (r,c,dr,dc,skipBlocks=true) => {
    let row=r+dr,col=c+dc;
    while (row >= 0 && row < grid.length && col >= 0 && col < grid[0].length) {
      if (!skipBlocks || grid[row][col] !== null) {focusCell(row,col,dr ? 'down' : 'across'); return;}
      row += dr; col += dc;
    }
  };
  const toggleBlock = (r,c) => {
    remember(); grid[r][c] = grid[r][c] === null ? '' : null; active = [r,c];
    sync(); render(); focusCell(r,c);
  };
  const render = () => {
    scan(); board.replaceChildren(); controls.clear();
    board.style.setProperty('--cols',grid[0].length);
    rowField.value = grid.length; colField.value = grid[0].length;
    const numbers = new Map(slots.map(slot => [`${slot.row},${slot.col}`,slot.number]));
    for (let r=0; r<grid.length; r++) {
      for (let c=0; c<grid[0].length; c++) {
        const blocked = grid[r][c] === null;
        const wrapper = document.createElement('div'); wrapper.className = 'crossword-author-cell' + (blocked ? ' blocked' : '');
        const number = document.createElement('span'); number.textContent = numbers.get(`${r},${c}`) || ''; number.className = 'crossword-cell-number';
        const input = document.createElement(blocked ? 'button' : 'input');
        if (blocked) {input.type = 'button'; input.textContent = '■';}
        else {input.maxLength = 1; input.autocomplete = 'off'; input.spellcheck = false; input.value = grid[r][c].toUpperCase();}
        input.setAttribute('aria-label',`Row ${r+1}, column ${c+1}${blocked ? ', blocked' : ', letter'}`);
        input.addEventListener('focus',() => {active = [r,c]; if (input.tagName === 'INPUT') input.select(); highlight();});
        input.addEventListener('dblclick',event => {event.preventDefault(); toggleBlock(r,c);});
        if (!blocked) {
          input.addEventListener('input',() => {
            remember(); input.value = input.value.replace(/[^a-z]/gi,'').toUpperCase(); grid[r][c] = input.value.toLowerCase();
            sync(); scan(); renderClues();
            const dr = direction === 'down' ? 1 : 0,dc = direction === 'across' ? 1 : 0;
            if (input.value && r+dr < grid.length && c+dc < grid[0].length && grid[r+dr][c+dc] !== null) focusCell(r+dr,c+dc);
          });
          input.addEventListener('paste',event => {
            const letters = event.clipboardData.getData('text').replace(/[^a-z]/gi,'').toLowerCase();
            if (!letters) return;
            event.preventDefault(); remember();
            let row=r,col=c;
            for (const letter of letters) {
              if (row >= grid.length || col >= grid[0].length || grid[row][col] === null) break;
              grid[row][col] = letter; active = [row,col];
              row += direction === 'down' ? 1 : 0; col += direction === 'across' ? 1 : 0;
            }
            sync(); render(); focusCell(...active);
          });
        }
        input.addEventListener('keydown',event => {
          if (event.key === '#' || event.key === '.' || blocked && (event.key === 'Enter' || event.key === ' ')) {event.preventDefault(); toggleBlock(r,c); return;}
          if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z') {event.preventDefault(); restore(event.shiftKey ? redo : undo,event.shiftKey ? undo : redo); return;}
          if (event.key === 'Enter') {event.preventDefault(); direction = direction === 'across' ? 'down' : 'across'; highlight(); return;}
          const delta = {ArrowUp:[-1,0],ArrowDown:[1,0],ArrowLeft:[0,-1],ArrowRight:[0,1]}[event.key];
          if (delta) {event.preventDefault(); move(r,c,...delta);}
          if (event.key === 'Backspace' && !blocked && !input.value) {event.preventDefault(); move(r,c,direction === 'down' ? -1 : 0,direction === 'across' ? -1 : 0);}
        });
        wrapper.append(number,input); board.append(wrapper); controls.set(`${r},${c}`,{wrapper,input});
      }
    }
    renderClues(); highlight();
  };
  const restore = (from,to) => {
    if (!from.length) return;
    to.push(snapshot()); const saved = JSON.parse(from.pop()); grid = saved.grid; clues = saved.clues;
    active = [Math.min(active[0],grid.length-1),Math.min(active[1],grid[0].length-1)];
    sync(); render(); focusCell(...active);
  };
  const runTool = async (action='analyze') => {
    if (busy) return;
    const currentRevision = revision;
    busy = true;
    for (const id of ['crossword-check','crossword-generate','crossword-example']) document.getElementById(id).disabled = true;
    validation.textContent = action === 'generate' ? 'Arranging your words…' : 'Checking the board and clues…'; validation.className = 'notice';
    try {
      const response = await fetch('/studio/crossword/tools',{
        method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':document.querySelector('meta[name="csrf-token"]').content},
        body:JSON.stringify({action,layout:{grid,clues},entries:crosswordEditor.querySelector('[name="entries"]').value})
      });
      if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('Session expired');
      const report = await response.json();
      if (revision !== currentRevision) {validation.textContent = 'The board changed during the check. Please check it again.'; return;}
      if (report.layout) {remember(); grid = report.layout.grid; clues = report.layout.clues; active = [0,0]; sync(); render();}
      checkedSlots = new Map((report.slots || []).map(slot => [slot.key,slot])); renderClues();
      validation.replaceChildren(); validation.className = report.valid ? 'success' : 'notice';
      const heading = document.createElement('p'); heading.textContent = report.valid ? 'All words and clues are complete. This crossword is ready to publish.' : 'You can save this draft now. Before publishing:'; validation.append(heading);
      if (report.errors?.length) {
        const list = document.createElement('ul');
        for (const error of report.errors) {const item = document.createElement('li'); item.textContent = error; list.append(item);}
        validation.append(list);
      }
    } catch {validation.textContent = 'The crossword could not be checked. Your edits are still here; refresh to sign in again if needed.';}
    finally {busy = false; for (const id of ['crossword-check','crossword-generate','crossword-example']) document.getElementById(id).disabled = false;}
  };
  document.querySelector('#crossword-resize').addEventListener('click',() => {
    const rows = Number(rowField.value),cols = Number(colField.value);
    if (!Number.isInteger(rows) || !Number.isInteger(cols) || rows < 3 || rows > 25 || cols < 3 || cols > 25) {validation.className = 'notice'; validation.textContent = 'Choose 3–25 rows and columns.'; return;}
    remember(); grid = Array.from({length:rows},(_,r) => Array.from({length:cols},(_,c) => grid[r]?.[c] ?? (r < grid.length && c < grid[0].length ? null : '')));
    active = [Math.min(active[0],rows-1),Math.min(active[1],cols-1)]; sync(); render();
  });
  document.querySelector('#crossword-block').addEventListener('click',() => toggleBlock(...active));
  document.querySelector('#crossword-undo').addEventListener('click',() => restore(undo,redo));
  document.querySelector('#crossword-redo').addEventListener('click',() => restore(redo,undo));
  document.querySelector('#crossword-zoom').addEventListener('input',event => board.style.setProperty('--cell-size',event.target.value+'px'));
  document.querySelector('#crossword-check').addEventListener('click',() => runTool());
  document.querySelector('#crossword-generate').addEventListener('click',() => runTool('generate'));
  document.querySelector('#crossword-example').addEventListener('click',() => {
    crosswordEditor.querySelector('[name="entries"]').value = 'CAT | A pet that purrs\nCAR | A vehicle\nART | Painting or sculpture'; runTool('generate');
  });
  form.addEventListener('submit',() => {if (document.querySelector('#kind').value === 'crossword') layoutField.value = snapshot();});
  try {
    const saved = JSON.parse(layoutField.value || 'null');
    if (saved && Array.isArray(saved.grid) && saved.grid.length >= 3 && saved.grid.length <= 25 && saved.grid.every(row => Array.isArray(row) && row.length === saved.grid[0].length && row.every(cell => cell === null || typeof cell === 'string' && /^[a-zA-Z]?$/.test(cell))) && saved.grid[0].length >= 3 && saved.grid[0].length <= 25) {
      grid = saved.grid.map(row => row.map(cell => cell === null ? null : cell.toLowerCase()));
      clues = saved.clues && typeof saved.clues === 'object' && !Array.isArray(saved.clues) ? saved.clues : {};
    }
  } catch { /* Keep a blank board if a rejected layout cannot be read. */ }
  const fitWorkspace = () => requestAnimationFrame(() => {
    const workbench = crosswordEditor.querySelector('.crossword-workbench');
    if (document.body.classList.contains('author-wide') && window.innerWidth > 700) {
      workbench.style.setProperty('--work-height',Math.max(280,window.innerHeight-workbench.getBoundingClientRect().top-90)+'px');
    }
  });
  window.addEventListener('resize',fitWorkspace);
  document.addEventListener('author-workspace-open',fitWorkspace);
  render(); sync(false); fitWorkspace();
}
