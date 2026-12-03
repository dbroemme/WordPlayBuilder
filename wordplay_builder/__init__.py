"""Flask setup and routes for WordPlay Builder."""
import functools
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time
from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import TooManyRequests
from werkzeug.security import check_password_hash, generate_password_hash
from .games import Lexicon, default_registry
from .games.crossword_tools import analyze_layout, to_layout
from .games.maze_tools import inspect_maze, populate_maze

SCHEMA = '''
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
 password_hash TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS login_failures (
 address TEXT NOT NULL, happened REAL NOT NULL);
CREATE INDEX IF NOT EXISTS login_failures_address ON login_failures(address, happened);
CREATE TABLE IF NOT EXISTS puzzles (
 id INTEGER PRIMARY KEY, author_id INTEGER NOT NULL REFERENCES users(id),
 title TEXT NOT NULL, description TEXT NOT NULL, kind TEXT NOT NULL,
 fields TEXT NOT NULL, draft TEXT NOT NULL, published TEXT,
 published_title TEXT, published_description TEXT,
 version INTEGER NOT NULL DEFAULT 0, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS attempts (
 id INTEGER PRIMARY KEY, puzzle_id INTEGER NOT NULL REFERENCES puzzles(id),
 user_id INTEGER REFERENCES users(id), version INTEGER NOT NULL,
 solved INTEGER NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS feedback (
 id INTEGER PRIMARY KEY, puzzle_id INTEGER NOT NULL REFERENCES puzzles(id),
 user_id INTEGER NOT NULL REFERENCES users(id), rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
 comment TEXT NOT NULL, version INTEGER NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(puzzle_id, user_id));
CREATE INDEX IF NOT EXISTS attempts_puzzle ON attempts(puzzle_id);
'''


def create_app(config=None, *, instance_path=None):
    app = Flask(__name__, instance_relative_config=True, instance_path=instance_path)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    app.config.update(DATABASE=str(Path(app.instance_path) / 'puzzles.sqlite3'),
                      MAX_CONTENT_LENGTH=256*1024, SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE='Lax')
    app.config.from_prefixed_env(prefix='WORDPLAY_BUILDER')
    if config:
        app.config.update(config)
    if not app.config.get('SECRET_KEY'):
        secret = Path(app.instance_path) / 'secret.key'
        try:
            with open(secret, 'x', opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
                f.write(secrets.token_hex(32))
        except FileExistsError:
            pass
        app.config['SECRET_KEY'] = secret.read_text().strip()
    root = Path(__file__).resolve().parent.parent
    app.extensions['lexicon'] = Lexicon(root / 'data/words.txt', root / 'data/extra_words.txt')
    app.extensions['games'] = default_registry()

    def db():
        if 'db' not in g:
            g.db = sqlite3.connect(app.config['DATABASE'], timeout=10)
            g.db.row_factory = sqlite3.Row
            g.db.execute('PRAGMA foreign_keys=ON')
        return g.db

    with app.app_context():
        db().executescript(SCHEMA)
        db().commit()

    @app.teardown_appcontext
    def close_db(error=None):
        connection = g.pop('db', None)
        if connection is not None:
            connection.close()

    @app.before_request
    def prepare():
        g.user = db().execute('SELECT id, username FROM users WHERE id=?', (session.get('user_id'),)).fetchone()
        if 'csrf' not in session:
            session['csrf'] = secrets.token_hex(32)
        if request.method == 'POST':
            token = request.headers.get('X-CSRF-Token') or request.form.get('csrf', '')
            if not hmac.compare_digest(session['csrf'], token):
                abort(400, description='Your form expired. Refresh the page and try again.')

    @app.after_request
    def headers(response):
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Cache-Control'] = 'no-store'
        return response

    def login_required(view):
        @functools.wraps(view)
        def wrapped(*args, **kwargs):
            if not g.user:
                flash('Sign in to create puzzles or leave feedback.')
                return redirect(url_for('login'))
            return view(*args, **kwargs)
        return wrapped

    def puzzle_by_id(puzzle_id, owner=False):
        puzzle = db().execute('SELECT p.*, u.username FROM puzzles p JOIN users u ON u.id=p.author_id WHERE p.id=?', (puzzle_id,)).fetchone()
        if not puzzle or (owner and (not g.user or puzzle['author_id'] != g.user['id'])):
            abort(404)
        return puzzle

    @app.context_processor
    def context():
        return dict(games=app.extensions['games'])

    @app.route('/')
    def index():
        kind = request.args.get('kind', '')
        puzzles = db().execute('''SELECT p.*, u.username,
          (SELECT ROUND(AVG(rating),1) FROM feedback f WHERE f.puzzle_id=p.id AND f.version=p.version) rating
          FROM puzzles p JOIN users u ON u.id=p.author_id
          WHERE published IS NOT NULL AND (?='' OR kind=?) ORDER BY updated DESC, p.id DESC''', (kind, kind)).fetchall()
        return render_template('index.html', puzzles=puzzles, selected=kind)

    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if request.method == 'POST':
            username, password = request.form.get('username', '').strip(), request.form.get('password', '')
            if not (3 <= len(username) <= 30 and all(c.isascii() and (c.isalnum() or c in '_-') for c in username)):
                flash('Use 3–30 letters, numbers, underscores, or hyphens for your username.')
            elif not 10 <= len(password) <= 128:
                flash('Choose a password of 10–128 characters.')
            else:
                try:
                    cursor = db().execute('INSERT INTO users(username,password_hash) VALUES (?,?)', (username, generate_password_hash(password)))
                    db().commit()
                    session.clear()
                    session['user_id'] = cursor.lastrowid
                    return redirect(url_for('studio'))
                except sqlite3.IntegrityError:
                    flash('That username is already taken.')
        return render_template('auth.html', registering=True)

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            # Keep raw IP addresses out of the database. Use the connecting address;
            # forwarded headers need a trusted proxy setup before we can use them.
            signing_key = app.secret_key
            if isinstance(signing_key, str):
                signing_key = signing_key.encode()
            peer_address = (request.remote_addr or 'local').encode()
            address = hmac.new(signing_key, peer_address, 'sha256').hexdigest()
            now = time.time()
            db().execute('DELETE FROM login_failures WHERE happened<?', (now-300,))
            count = db().execute('SELECT COUNT(*) FROM login_failures WHERE address=?', (address,)).fetchone()[0]
            db().commit()
            if count >= 10:
                return render_template('error.html', error=TooManyRequests(description='Too many unsuccessful sign-ins. Try again in five minutes.')), 429, {'Retry-After':'300'}
            user = db().execute('SELECT * FROM users WHERE username=?', (request.form.get('username', ''),)).fetchone()
            password = request.form.get('password', '')
            if user and len(password) <= 128 and check_password_hash(user['password_hash'], password):
                session.clear()
                session['user_id'] = user['id']
                return redirect(url_for('studio'))
            db().execute('INSERT INTO login_failures(address,happened) VALUES (?,?)', (address, now))
            db().commit()
            flash('Username or password was not recognized.')
        return render_template('auth.html', registering=False)

    @app.post('/logout')
    def logout():
        session.clear()
        return redirect(url_for('index'))

    @app.route('/studio')
    @login_required
    def studio():
        puzzles = db().execute('SELECT * FROM puzzles WHERE author_id=? ORDER BY updated DESC, id DESC', (g.user['id'],)).fetchall()
        return render_template('studio.html', puzzles=puzzles)

    @app.route('/studio/new', methods=['GET', 'POST'])
    @app.route('/studio/<int:puzzle_id>/edit', methods=['GET', 'POST'])
    @login_required
    def edit(puzzle_id=None):
        puzzle = puzzle_by_id(puzzle_id, owner=True) if puzzle_id else None
        fields = json.loads(puzzle['fields']) if puzzle else dict(kind=request.args.get('kind', 'crossword'))
        if puzzle and puzzle['kind'] == 'crossword':
            fields['crossword_layout'] = json.dumps(to_layout(json.loads(puzzle['draft'])))
        if puzzle and puzzle['kind'] == 'maze':
            draft = json.loads(puzzle['draft'])
            layout = {key: draft.get(key) for key in ('grid', 'path', 'placements', 'rules', 'endpoint_mode', 'start', 'finish')}
            layout['endpoint_mode'] = draft.get('endpoint_mode', 'marked')
            layout['path'] = draft.get('path', [])
            layout['placements'] = draft.get('placements', [])
            fields['maze_layout'] = json.dumps(layout)
            fields['maze_size'] = len(draft['grid'])
        if request.method == 'POST':
            fields = request.form.to_dict()
            kind = puzzle['kind'] if puzzle else fields.get('kind', '')
            game = app.extensions['games'].get(kind)
            try:
                if not game:
                    raise ValueError('Choose a supported game type.')
                title, description = fields.get('title', '').strip(), fields.get('description', '').strip()
                if not 3 <= len(title) <= 100 or len(description) > 1000:
                    raise ValueError('Use a title of 3–100 characters and a description up to 1,000 characters.')
                draft = game.build(fields, app.extensions['lexicon'])
                stored = {k:v for k,v in fields.items() if k != 'csrf'}
                stored['kind'] = kind
                if kind == 'crossword':
                    stored['crossword_layout'] = json.dumps(to_layout(draft))
                if kind == 'maze':
                    stored['maze_layout'] = json.dumps({key: draft[key] for key in ('grid', 'path', 'placements', 'rules', 'endpoint_mode', 'start', 'finish')})
                    stored['maze_size'] = len(draft['grid'])
                values = (title, description, json.dumps(stored), json.dumps(draft))
                if puzzle:
                    db().execute('UPDATE puzzles SET title=?,description=?,fields=?,draft=?,updated=CURRENT_TIMESTAMP WHERE id=?', values + (puzzle_id,))
                else:
                    cursor = db().execute('INSERT INTO puzzles(title,description,fields,draft,kind,author_id) VALUES (?,?,?,?,?,?)', values + (kind, g.user['id']))
                    puzzle_id = cursor.lastrowid
                db().commit()
                if kind == 'crossword' and request.form.get('intent') == 'save':
                    flash('Draft saved. You can keep editing.')
                    return redirect(url_for('edit',puzzle_id=puzzle_id))
                flash('Draft saved. Preview it, then publish when you’re ready.')
                return redirect(url_for('preview', puzzle_id=puzzle_id))
            except ValueError as error:
                flash(str(error))
        return render_template('editor.html', puzzle=puzzle, fields=fields)

    @app.post('/studio/crossword/tools')
    @login_required
    def crossword_tools():
        payload = request.get_json(silent=True)
        if not isinstance(payload,dict):
            abort(400)
        try:
            layout = payload.get('layout')
            if payload.get('action') == 'generate':
                if not isinstance(payload.get('entries'),str):
                    abort(400)
                puzzle = app.extensions['games']['crossword'].build({'entries':payload['entries']},app.extensions['lexicon'])
                layout = to_layout(puzzle)
            report = analyze_layout(layout,app.extensions['lexicon'])
            if payload.get('action') == 'generate':
                report['layout'] = layout
            return jsonify(report)
        except ValueError as error:
            return jsonify(valid=False,errors=[str(error)],slots=[]),400

    @app.post('/studio/maze/tools')
    @login_required
    def maze_tools():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or not isinstance(payload.get('words'), str):
            abort(400)
        try:
            layout = payload.get('layout')
            if payload.get('action') == 'populate':
                layout = populate_maze(payload['words'], layout, app.extensions['lexicon'])
            report = inspect_maze(payload['words'], layout, app.extensions['lexicon'])
            if payload.get('action') == 'populate':
                report['layout'] = layout
            return jsonify(report)
        except ValueError as error:
            return jsonify(valid=False, messages=[str(error)], word_results=[], route='unchecked'), 400

    @app.get('/studio/<int:puzzle_id>/preview')
    @login_required
    def preview(puzzle_id):
        puzzle = puzzle_by_id(puzzle_id, owner=True)
        return render_template('play.html', puzzle=puzzle, data=app.extensions['games'][puzzle['kind']].public(json.loads(puzzle['draft'])), preview=True, feedback=[], draft_ready=json.loads(puzzle['draft']).get('ready',True))

    @app.post('/studio/<int:puzzle_id>/publish')
    @login_required
    def publish(puzzle_id):
        puzzle = puzzle_by_id(puzzle_id, owner=True)
        if puzzle['kind'] == 'crossword':
            errors = app.extensions['games']['crossword'].publication_errors(json.loads(puzzle['draft']),app.extensions['lexicon'])
            if errors:
                flash('This crossword is not ready to publish. ' + ' '.join(errors[:4]))
                return redirect(url_for('edit',puzzle_id=puzzle_id))
        db().execute('UPDATE puzzles SET published=draft,published_title=title,published_description=description,version=version+1,updated=CURRENT_TIMESTAMP WHERE id=?', (puzzle_id,))
        db().commit()
        flash('Puzzle published. You can share this page with other players.')
        return redirect(url_for('play', puzzle_id=puzzle_id))

    @app.post('/studio/<int:puzzle_id>/unpublish')
    @login_required
    def unpublish(puzzle_id):
        puzzle_by_id(puzzle_id, owner=True)
        db().execute('UPDATE puzzles SET published=NULL WHERE id=?', (puzzle_id,))
        db().commit()
        flash('Puzzle unpublished. Your draft is still in the studio.')
        return redirect(url_for('studio'))

    @app.get('/puzzles/<int:puzzle_id>')
    def play(puzzle_id):
        puzzle = puzzle_by_id(puzzle_id)
        if not puzzle['published']:
            abort(404)
        feedback = db().execute('SELECT f.*,u.username FROM feedback f JOIN users u ON u.id=f.user_id WHERE puzzle_id=? ORDER BY f.id DESC LIMIT 50', (puzzle_id,)).fetchall()
        return render_template('play.html', puzzle=puzzle, data=app.extensions['games'][puzzle['kind']].public(json.loads(puzzle['published'])), preview=False, feedback=feedback)

    @app.post('/puzzles/<int:puzzle_id>/check')
    def check(puzzle_id):
        puzzle = puzzle_by_id(puzzle_id)
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            abort(400)
        is_preview = payload.get('preview') is True
        if is_preview:
            puzzle_by_id(puzzle_id, owner=True)
            source = puzzle['draft']
        else:
            source = puzzle['published']
            if not source:
                abort(404)
            if payload.get('version') != puzzle['version']:
                return jsonify(solved=False, message='This puzzle has a new edition. Refresh before checking.'), 409
        solved, message = app.extensions['games'][puzzle['kind']].check(json.loads(source), payload.get('answer'), app.extensions['lexicon'])
        if not is_preview:
            db().execute('INSERT INTO attempts(puzzle_id,user_id,version,solved) VALUES (?,?,?,?)', (puzzle_id, g.user['id'] if g.user else None, puzzle['version'], int(solved)))
            db().commit()
        return jsonify(solved=solved, message=message)

    @app.post('/puzzles/<int:puzzle_id>/feedback')
    @login_required
    def feedback(puzzle_id):
        puzzle = puzzle_by_id(puzzle_id)
        if not puzzle['published']:
            abort(404)
        try:
            rating = int(request.form.get('rating', ''))
        except ValueError:
            rating = 0
        comment = request.form.get('comment', '').strip()
        if not 1 <= rating <= 5 or len(comment) > 1000:
            abort(400, description='Choose 1–5 stars and a comment up to 1,000 characters.')
        db().execute('''INSERT INTO feedback(puzzle_id,user_id,rating,comment,version) VALUES (?,?,?,?,?)
          ON CONFLICT(puzzle_id,user_id) DO UPDATE SET rating=excluded.rating,comment=excluded.comment,version=excluded.version,created=CURRENT_TIMESTAMP''', (puzzle_id, g.user['id'], rating, comment, puzzle['version']))
        db().commit()
        flash('Thanks for the feedback. It’s been saved.')
        return redirect(url_for('play', puzzle_id=puzzle_id))

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def error_page(error):
        return render_template('error.html', error=error), error.code

    return app
