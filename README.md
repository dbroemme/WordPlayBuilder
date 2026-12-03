# WordPlay Builder

WordPlay Builder is an app that enables people to make their own word games, publish them, and get feedback from other players. The first priority is getting crosswords, word ladders, and word mazes working well. Other puzzle types will follow later.
<br/>
<div style="display: flex; gap: 10px;">
<img src="./images/WordPlayHomePage.png" alt="WordPlay Builder Home Page" width="500">
<img src="./images/CrosswordEditor.png" alt="Crossword Editor" width="500">
</div>
<br/>

The architecture is a Python Flask app with a local SQLite database. Everything the app needs is included in the project, including the dictionary.

## Run it locally

You need Python 3.10 or newer. Flask is the only direct dependency.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000**, create an account, and go to **My studio**. Choose a game, enter its title and description, then click **Open editor**. Save your draft, try it in the preview, then publish it. Existing puzzles open directly in their editor.

Anyone can play published puzzles. You'll need an account to create puzzles or leave feedback.

The app automatically creates its database and session-signing key in `instance/` on first start.

## Games so far

| Game | What you enter | How it plays |
| --- | --- | --- |
| Crossword | Type into a board and write its Across/Down clues side by side. A word-list generator is also available. | Fill the white squares. Click a clue to move to its first letter, or use the arrow keys. |
| Word ladder | Start and end words of the same length, plus a move limit. The app checks that a solution exists. | Change one letter at a time, making a valid word at each step. Any valid solution within the limit counts. |
| Word maze | 2–8 different words totaling 4–36 letters. Place whole words, or generate an overlapping layout. | Select each word from its first to last tile, reading right or down. The selected words must share letter tiles in one connected network. |

The generators are basic right now. Crossword placement tries crossings without backtracking, so it can fail even when a layout is possible. Try replacing a word or changing the order of equal-length words. Word mazes use bounded backtracking to place straight words around shared letters. Some word sets cannot overlap at all; for example, CAT and DOG have no shared letter.

These games accept A–Z words of 2–20 letters. Ladders are limited to 8 letters and 12 moves. Apostrophes and other characters can exist in the dictionary, but these games don't support them yet.

## Authoring a crossword

After the title and description step, the crossword editor uses the full screen width. The board stays on the left and the Across/Down clues stay on the right. Large boards and clue lists scroll within their panels. On a narrow screen, the panels stack.

- Type a letter directly into an open square. Typing advances through the current word; pasted letters fill the current across/down run.
- Double-click a square to block or unblock it. Unblocking creates an empty white square. **Toggle block**, the `#` key, or Enter on a blocked square provide keyboard and touch alternatives.
- Arrow keys move between squares. Enter switches between across and down. Clicking a clue number focuses its first square; focusing a clue highlights its word in the board.
- Every across/down run of at least two open squares gets a numbered clue field, even while its letters are unfinished. Numbering updates when blocks change. Clue text stays associated with its direction and starting square, so review it if the answer changes.
- Resize the board to 3–25 rows and columns, adjust the cell size, and use **Undo** or **Redo** for board and clue edits. Resizing keeps the area shared by the old and new board; Undo restores cropped cells during that editing session.
- **Check puzzle** reports unfinished words, dictionary misses, missing clues, isolated squares, and disconnected board sections.
- **Save draft** keeps your place in the editor. Unfinished boards can be saved privately. **Save & preview** opens the player view; publishing is blocked until every word and clue is complete.
- **Start from a word list instead** generates a starting board from 2–15 `WORD | clue` lines. You can then change its board and clues directly. Existing generated crosswords also open in the board editor.

The details step can be reopened with **Edit name & description**. Leaving an editor with unsaved changes prompts a warning. Undo history is kept for the current page only; saved boards and clues survive reopening.

## Authoring a word maze

1. Enter 2–8 different target words, such as `cat car art`. Every word must be a straight line reading left-to-right or going down. Words cannot turn, reverse, run upward, go diagonally, or wrap between rows.
2. Each word must overlap another at one or more matching letter tiles. The shared letter can be anywhere in either word, including the middle. All words must belong to one connected network; touching side by side does not count.
3. Choose a 4 × 4 to 10 × 10 grid. Every word must fit within a single row or column. **New blank grid** clears the board; **Generate a layout** replaces it with a generated network and filler letters.
4. In **Place words** mode, choose a target word and a direction, then click its first tile. The editor places the whole word without overwriting conflicting letters. Use **Edit letters** to make individual changes.
5. **Auto-populate target words** searches for straight overlapping placements while preserving existing letters and your endpoint choices. It can use a later word to bridge other words. If no layout fits or the search limit is reached, your board stays unchanged.
6. **Fill empty squares** adds filler letters only. **Undo placement** restores the last placement or tool change. **Clear placements & endpoints** keeps the letters so you can find another network.
7. Choose marked or hidden endpoints. Designated start and finish tiles must both lie on the connected word network. Authors see S and F; players see ★ and F. Hidden endpoint coordinates are not sent to players.
8. **Validate maze** reports each word's straight-line presence separately from the overlap/connectivity check. **Save & preview** enforces the same rules again on the server. It can discover a valid network in a hand-filled board without saved placements.

Players select whole words by clicking their first and last tiles. Every target word must be selected once, and the chosen occurrences must overlap in one connected network. In marked mode that network must contain both endpoints. There is no longer a concatenated CATDOG letter trail for newly published mazes.

Older published trail puzzles keep their original play rules. Editing and republishing one converts its draft to the straight-word rules; its existing board may need changes. The old published edition is left alone until you republish.

The placement search has a work limit. Reaching it means a layout is unconfirmed, not proven impossible. Try fewer words, a larger board, or place the words yourself.

## Drafts and publishing

Your drafts and previews are private. Publishing saves a separate copy of the puzzle, title, and description, with an edition number. You can keep editing the draft while people play the published copy. Publish again when you want those edits to go live.

Unpublishing takes the puzzle off the public list and hides its page. It keeps your draft.

Answers are checked on the server. Crossword solutions aren't included in the data sent to the player. A word maze shows its target words because finding the path is the puzzle.

Players can leave one rating and comment per puzzle, and update them later. Feedback shows which edition it was written for. The puzzle list averages ratings for the current edition.

Progress isn't saved yet. Refreshing or leaving a page clears an unfinished game. The database records answer checks and whether they succeeded, but doesn't save the answers people entered.

## Users and authentication

Accounts live in the same local SQLite database as the puzzles. Flask uses a signed session cookie to keep people signed in, with a signing key saved in `instance/secret.key`.

Authors can edit and publish their own puzzles. There aren't any administrator roles, password resets, or account-management screens yet.

## The dictionary

`data/words.txt` has **370,105 words** from [dwyl/english-words](https://github.com/dwyl/english-words), downloaded on December 3, 2026. The dictionary's [public-domain dedication](data/DICTIONARY-LICENSE.txt) is included. The app doesn't download updates.

Add slang, regional spellings, or missing words to `data/extra_words.txt`, one word per line. Blank lines and lines starting with `#` are ignored. Matching ignores case and treats curly and straight apostrophes alike. Restart the app after editing these files.

The word list is intentionally permissive. It includes obscure words and currently does not have a profanity filter.

## Building your own games

The rules live in `wordplay_builder.games`, which doesn't depend on Flask. You can use those components in a script, another app, or a new game type here.

| Component | What it does |
| --- | --- |
| `Lexicon` | Loads local word files, checks words, finds one-letter neighbors, and searches for a shortest ladder within a move limit. |
| `LetterGrid` | Checks grid boundaries and follows paths, rejecting jumps and repeated squares. |
| `one_letter_apart` | Checks whether two words differ by exactly one letter. |
| `Game` | Defines the methods each game needs: `build`, `public`, and `check`. |
| `Registry` | Registers games by key and rejects duplicate keys. |
| `Crossword`, `WordLadder`, `WordMaze` | The three current game engines, in `wordplay_builder.games.word_games`. |

For example, here is an example script to try a ladder without the web app:

```python
from pathlib import Path
from wordplay_builder.games import Lexicon
from wordplay_builder.games.word_games import WordLadder

root = Path(__file__).resolve().parent
words = Lexicon(root / "data/words.txt", root / "data/extra_words.txt")

game = WordLadder()
puzzle = game.build({"start": "cold", "end": "warm", "limit": 5}, words)
solved, message = game.check(puzzle, "cold cord card ward warm", words)
print(message)
```

To add a game:

1. Subclass `Game` and give it a unique `key` and a `label`.
2. Implement `build(fields, lexicon)`. Validate the author's input and return puzzle data that can be stored as JSON. Raise `ValueError` with a useful message when something doesn't work.
3. Implement `public(puzzle)`. Return the data players need, leaving out any hidden answers.
4. Implement `check(puzzle, answer, lexicon)`. Check the player's answer and return `(solved, message)`.
5. Register an instance in `default_registry()` or your own registry.
6. Add fields to `templates/editor.html`, a description to the studio cards, and player controls in `templates/play.html` and `static/app.js`.
7. Test both the rules and the web flow. Check answers against the stored puzzle, not values supplied by the browser.

Registering a game doesn't create its interface yet. The UI currently has separate implementations for the three built-in games. Making that easier to extend is on the TODO list.

## Project layout

```text
app.py                        Starts the local server; also the WSGI entry point
wordplay_builder/__init__.py   Flask setup, database tables, accounts, and routes
wordplay_builder/games/        Game rules and shared components
wordplay_builder/templates/    HTML templates
wordplay_builder/static/       CSS and JavaScript
data/                         Dictionary, extra words, and dictionary license
tests/                        Regression tests
instance/                     Local database and signing key (gitignored)
```

## Configuration and hosting

Flask reads environment variables starting with `WORDPLAY_BUILDER_` at startup. For example:

```sh
export WORDPLAY_BUILDER_DATABASE=/absolute/path/to/puzzles.sqlite3
export WORDPLAY_BUILDER_SECRET_KEY='a-long-random-private-signing-key'
python app.py
```

Without a supplied key, the app creates `instance/secret.key` with owner-only permissions. Keeping that key lets sessions survive a restart.

Database tables are created automatically, but there's no migration system yet. Changes to existing tables will need explicit migrations.

If you are going to publicly host this, be sure to use a production WSGI server to serve `app:app` behind HTTPS. Set `WORDPLAY_BUILDER_SESSION_COOKIE_SECURE=true` when using HTTPS. A production server isn't in the current configuration yet.

## Tests

```sh
source .venv/bin/activate
python -m unittest discover -s tests -v
```

The tests use temporary SQLite databases and Flask's test client. They cover the game engines, invalid answers, draft privacy, publishing, feedback updates, HTML escaping, CSRF checks, sign-in limits, and first-start setup. They use `unittest`, so there's no extra test package to install.

## TODO

There is a lot left to do. I'd like to focus on authoring and publishing the first three games before adding new types. These are open tasks, with no release dates attached.

### Authoring

- [ ] Try multiple crossword layouts with backtracking, and explain which words couldn't be connected.
- [ ] Generate word mazes with branching paths and difficulty settings.
- [ ] Help ladder authors judge difficulty using shortest solutions and word familiarity, while keeping the permissive dictionary available.
- [ ] Add autosave and undo/redo to the remaining editors.
- [ ] Let authors duplicate puzzles, compare editions, and restore an earlier edition to a draft.

### Playing and feedback

- [ ] Save unfinished games locally and let signed-in players resume the same published edition.
- [ ] Add optional hints and a summary when a puzzle is finished.
- [ ] Add search, tags, difficulty labels, sorting, and pagination to the puzzle list.
- [ ] Give authors a view of feedback and play statistics by edition.
- [ ] Add reporting and moderation tools for puzzles, comments, and accounts.
- [ ] Test more phones, keyboard navigation, and screen readers, especially for crosswords and mazes.

### Components and new games

- [ ] Register editor fields and player controls alongside the rules for each game type.
- [ ] Pull out shared code as the engines develop, and add runnable examples of new game types.
- [ ] Add local tools for managing slang and regional words, plus an optional familiar-word list for easier puzzles.
- [ ] Try traditional mazes, word searches, and other puzzle ideas once the initial authoring tools are in good shape.
- [ ] Define a versioned import/export format so people can share and back up puzzles without an external service.

### Maintenance and hosting

- [ ] Add SQLite migrations and backup/restore commands.
- [ ] Add account management and a way to recover accounts without an email service.
- [ ] Document and test a production setup, including HTTPS, proxy settings, and abuse limits.
- [ ] Expand tests for browser interactions, generation edge cases, simultaneous edits and publishing, and running with outbound networking disabled.

The project only needs a basic `pip install` and I would like to keep it that way, keeping dependencies to a minimum.

## License

The application uses the [MIT license](LICENSE). The bundled dictionary has its own public-domain dedication, linked above.
