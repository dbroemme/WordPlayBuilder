'use strict';
const authorForm = document.querySelector('#author-form');
if (authorForm) {
  const details = document.querySelector('#author-details');
  const workspace = document.querySelector('#author-workspace');
  const title = authorForm.querySelector('[name="title"]');
  const description = authorForm.querySelector('[name="description"]');
  const picker = document.querySelector('#kind');
  let editing = false;
  let dirty = false;
  const setDirty = value => {dirty = value; document.querySelector('#author-save-status').textContent = value ? 'Unsaved changes. Save a draft to keep your work.' : 'Saving a draft won’t change the published edition.';};
  const render = () => {
    details.hidden = editing;
    workspace.hidden = !editing;
    document.body.classList.toggle('author-wide',editing && picker.value === 'crossword');
    document.querySelector('#author-puzzle-name').textContent = title.value || 'Your puzzle';
    document.querySelector('#author-game-label').textContent = picker.options[picker.selectedIndex].textContent + ' editor';
    document.querySelector('#maze-editor-panel').hidden = picker.value !== 'maze';
    document.querySelector('#author-save-draft').hidden = picker.value !== 'crossword';
    document.dispatchEvent(new Event('author-workspace-open'));
  };
  document.querySelector('#author-continue').addEventListener('click', () => {
    if (!title.reportValidity() || !description.reportValidity()) return;
    editing = true; render();
    document.querySelector('#author-puzzle-name').scrollIntoView({block:'start'});
  });
  document.querySelector('#author-edit-details').addEventListener('click', () => {editing = false; render(); title.focus();});
  picker.addEventListener('change',render);
  authorForm.addEventListener('input', () => setDirty(true));
  authorForm.addEventListener('author-change', () => setDirty(true));
  authorForm.addEventListener('submit', () => {if (picker.value !== 'maze') dirty = false;});
  // Maze saving uses an async check followed by native submit, which skips submit events.
  window.addEventListener('beforeunload',event => {
    if (dirty && !authorForm.dataset.saving) {event.preventDefault(); event.returnValue = '';}
  });
  for (const notice of document.querySelectorAll('main > .notice')) {
    if (notice.textContent.startsWith('Draft saved.')) {document.querySelector('#author-save-status').textContent = notice.textContent; notice.remove();}
  }
  editing = authorForm.dataset.existing === 'true';
  render();
}
