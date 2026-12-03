import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from wordplay_builder import create_app
from wordplay_builder.games import Game, Lexicon, LetterGrid, Registry, default_registry, one_letter_apart

ROOT = Path(__file__).resolve().parent.parent


class EnginesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lexicon = Lexicon(ROOT/'data/words.txt', ROOT/'data/extra_words.txt')
        cls.games = default_registry()

    def test_shared_grid_and_extension_contract(self):
        grid = LetterGrid([list('cat'), list('dog')])
        self.assertEqual(grid.trace([(0,0),(0,1),(0,2)]), 'cat')
        self.assertEqual(set(grid.neighbors(0,0)), {(0,1),(1,0)})
        for path in ([(0,0),(0,2)], [(0,0),(0,1),(0,0)], [(99,0)], [('0',0)]):
            with self.assertRaises(ValueError): grid.trace(path)
        with self.assertRaises(ValueError): LetterGrid([['a'],['b','c']])
        self.assertTrue(one_letter_apart('cat','cot'))
        self.assertFalse(one_letter_apart('cat','cat'))
        class Echo(Game):
            key, label = 'echo', 'Echo'
            def build(self, fields, lexicon): return {'answer':lexicon.require(fields['word'])}
            def public(self, puzzle): return {'length':len(puzzle['answer'])}
            def check(self, puzzle, answer, lexicon): return answer == puzzle['answer'], 'Checked'
        registry = Registry()
        echo = registry.register(Echo())
        puzzle = echo.build({'word':'cat'}, self.lexicon)
        self.assertEqual(echo.public(puzzle), {'length':3})
        self.assertTrue(echo.check(puzzle,'cat', self.lexicon)[0])
        with self.assertRaises(ValueError): registry.register(Echo())

    def test_permissive_local_dictionary(self):
        self.assertIn('yeet', self.lexicon)
        self.assertIn('crossword', self.lexicon)
        self.assertNotIn('zzzzzzzx', self.lexicon)

    def test_ladder_checks_every_move(self):
        game = self.games['ladder']
        puzzle = game.build(dict(start='cold', end='warm', limit=5), self.lexicon)
        self.assertTrue(game.check(puzzle, 'cold cord card ward warm', self.lexicon)[0])
        self.assertFalse(game.check(puzzle, 'cold warm', self.lexicon)[0])
        self.assertFalse(game.check(puzzle, 'cold zzzz warm', self.lexicon)[0])
        with self.assertRaises(ValueError):
            game.build(dict(start='cold', end='warm', limit=1), self.lexicon)

    def test_crossword_has_crossings_and_hides_solutions(self):
        game = self.games['crossword']
        puzzle = game.build(dict(entries='CAT | Feline\nCAR | Vehicle\nART | Creativity'), self.lexicon)
        self.assertEqual(len(puzzle['entries']), 3)
        self.assertTrue(all('word' not in e for e in game.public(puzzle)['entries']))
        answer, seen = {}, set()
        for entry in puzzle['entries']:
            cells = set()
            for i, ch in enumerate(entry['word']):
                r = entry['row'] + (i if entry['direction'] == 'down' else 0)
                c = entry['col'] + (i if entry['direction'] == 'across' else 0)
                key = f'{r},{c}'
                if key in answer: self.assertEqual(answer[key], ch)
                answer[key] = ch; cells.add(key)
            if seen: self.assertTrue(seen & cells)
            seen |= cells
        self.assertTrue(game.check(puzzle, answer, self.lexicon)[0])
        self.assertFalse(game.check(puzzle, {}, self.lexicon)[0])
        with self.assertRaises(ValueError):
            game.build(dict(entries='CAT | Feline\nDOG | Canine'), self.lexicon)

    def test_maze_generated_network_is_solvable(self):
        game = self.games['maze']
        for _ in range(15):
            puzzle = game.build(dict(words='cat car art'), self.lexicon)
            answer = {'selections':[entry['cells'] for entry in puzzle['placements']]}
            self.assertTrue(game.check(puzzle,answer,self.lexicon)[0])
            self.assertFalse(game.check(puzzle,{'selections':[]},self.lexicon)[0])
            for malformed in (None, {}, [[99,99]], {'selections':['bad']}):
                self.assertFalse(game.check(puzzle,malformed,self.lexicon)[0])


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.database = str(Path(cls.temp.name)/'test.sqlite3')
        cls.app = create_app({'TESTING':True, 'SECRET_KEY':'test-only', 'DATABASE':cls.database})

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        with sqlite3.connect(self.database) as db:
            for table in ('feedback','attempts','puzzles','users','login_failures'): db.execute(f'DELETE FROM {table}')
        self.client = self.app.test_client()

    def csrf(self, client=None):
        client = client or self.client
        client.get('/')
        with client.session_transaction() as session: return session['csrf']

    def post(self, path, data=None, client=None, **kwargs):
        client = client or self.client
        return client.post(path, data={'csrf':self.csrf(client), **(data or {})}, **kwargs)

    def register(self, client=None, username='maker'):
        return self.post('/register', dict(username=username,password='a-long-password'), client=client)

    def create(self, kind='ladder'):
        fields = dict(kind=kind,title='A little challenge',description='Have fun!',start='cold',end='warm',limit='5',entries='CAT | Feline\nCAR | Vehicle\nART | Creativity',words='cat car art')
        response = self.post('/studio/new', fields)
        self.assertEqual(response.status_code,302)
        with sqlite3.connect(self.database) as db: return db.execute('SELECT MAX(id) FROM puzzles').fetchone()[0]

    def check(self, pid, answer, client=None, **extra):
        client = client or self.client
        return client.post(f'/puzzles/{pid}/check', json=dict(answer=answer,version=1,**extra), headers={'X-CSRF-Token':self.csrf(client)})

    def test_first_start_creates_a_private_persistent_secret(self):
        with tempfile.TemporaryDirectory() as directory:
            first = create_app({'TESTING':True}, instance_path=directory)
            second = create_app({'TESTING':True}, instance_path=directory)
            self.assertEqual(first.secret_key, second.secret_key)
            self.assertEqual((Path(directory)/'secret.key').stat().st_mode & 0o777, 0o600)
            self.assertEqual(first.test_client().get('/').status_code,200)

    def test_author_publish_play_feedback_and_unpublish(self):
        self.register()
        pid = self.create()
        public = self.app.test_client()
        self.assertEqual(public.get(f'/puzzles/{pid}').status_code,404)
        self.assertEqual(public.get(f'/studio/{pid}/preview').status_code,302)
        self.assertEqual(self.client.get(f'/studio/{pid}/preview').status_code,200)
        self.assertTrue(self.check(pid,'cold cord card ward warm',preview=True).json['solved'])
        self.post(f'/studio/{pid}/publish')
        self.assertEqual(public.get(f'/puzzles/{pid}').status_code,200)
        self.assertTrue(self.check(pid,'cold cord card ward warm',client=public).json['solved'])
        self.assertFalse(self.check(pid,'cold warm',client=public).json['solved'])
        self.register(public, 'player')
        self.post(f'/puzzles/{pid}/feedback',dict(rating=5,comment='<script>bad</script>'),client=public)
        self.post(f'/puzzles/{pid}/feedback',dict(rating=4,comment='Nice puzzle'),client=public)
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM feedback').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM attempts').fetchone()[0],2)
        self.assertEqual(self.post(f'/studio/{pid}/publish',client=public).status_code,404)
        self.assertEqual(self.check(pid,[],client=public,preview=True).status_code,404)
        self.post(f'/studio/{pid}/unpublish')
        self.assertEqual(public.get(f'/puzzles/{pid}').status_code,404)

    def test_draft_changes_do_not_modify_live_edition(self):
        self.register(); pid = self.create(); self.post(f'/studio/{pid}/publish')
        self.post(f'/studio/{pid}/edit',dict(kind='ladder',title='A new title',description='new',start='cat',end='cot',limit=2))
        public = self.app.test_client()
        page = public.get(f'/puzzles/{pid}').get_data(as_text=True)
        self.assertIn('A little challenge',page); self.assertNotIn('A new title',page)
        self.assertTrue(self.check(pid,'cold cord card ward warm',client=public).json['solved'])
        self.post(f'/studio/{pid}/publish')
        self.assertEqual(self.check(pid,'cold cord card ward warm',client=public).status_code,409)

    def test_csrf_and_auth(self):
        self.assertEqual(self.client.post('/register',data=dict(username='oops',password='pass')).status_code,400)
        self.assertEqual(self.client.get('/studio').status_code,302)
        self.register(); self.post('/logout')
        self.post('/login',dict(username='maker',password='wrong'))
        self.assertEqual(self.client.get('/studio').status_code,302)
        self.post('/login',dict(username='MAKER',password='a-long-password'))
        self.assertEqual(self.client.get('/studio').status_code,200)
        self.assertEqual(self.client.get('/nothing').status_code,404)
        self.assertIn("connect-src 'self'",self.client.get('/').headers['Content-Security-Policy'])

    def test_sign_in_failures_are_throttled(self):
        for _ in range(10):
            response = self.post('/login',dict(username='missing',password='wrong'))
            self.assertEqual(response.status_code,200)
        self.assertEqual(self.post('/login',dict(username='missing',password='wrong')).status_code,429)

    def test_all_game_templates_and_escaping(self):
        self.register()
        for kind in ('crossword','maze','ladder'):
            pid = self.create(kind)
            preview = self.client.get(f'/studio/{pid}/preview')
            self.assertEqual(preview.status_code,200)
            self.post(f'/studio/{pid}/publish')
            self.assertEqual(self.client.get(f'/puzzles/{pid}').status_code,200)
        pid = self.create()
        self.post(f'/studio/{pid}/publish')
        self.post(f'/puzzles/{pid}/feedback',dict(rating=5,comment='<script>alert(1)</script>'))
        page = self.client.get(f'/puzzles/{pid}').get_data(as_text=True)
        self.assertNotIn('<script>alert(1)</script>',page)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;',page)
        self.assertEqual(self.post(f'/puzzles/{pid}/feedback',dict(rating=9)).status_code,400)
        self.assertEqual(self.client.get('/studio/new?kind=maze').status_code,200)


if __name__ == '__main__':
    unittest.main()
