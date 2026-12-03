"""Custom grids must survive editing and stay solvable after publication."""
import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from wordplay_builder import create_app
from wordplay_builder.games import Lexicon, default_registry

ROOT = Path(__file__).resolve().parent.parent


def custom_layout():
    # CAT reads across; ART goes down from CAT's middle letter A.
    grid = [list('cats'), list('srss'), list('stss'), list('ssss')]
    placements = [{'word':'cat','cells':[[0,0],[0,1],[0,2]]},
                  {'word':'art','cells':[[0,1],[1,1],[2,1]]}]
    return {'grid':grid,'placements':placements,'path':[]}


class MazeAuthoringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lexicon = Lexicon(ROOT/'data/words.txt', ROOT/'data/extra_words.txt')
        cls.game = default_registry()['maze']

    def build(self, layout):
        return self.game.build({'words':'cat art', 'maze_layout':json.dumps(layout)}, self.lexicon)

    def test_custom_path_and_letters_are_preserved(self):
        layout = custom_layout()
        puzzle = self.build(layout)
        self.assertEqual(puzzle['grid'], layout['grid'])
        self.assertEqual(puzzle['placements'], layout['placements'])
        self.assertEqual(puzzle['start'], [0,0])
        self.assertTrue(self.game.check(puzzle, {'selections':[entry['cells'] for entry in layout['placements']]}, self.lexicon)[0])
        self.assertNotIn('path', self.game.public(puzzle))
        self.assertIn('path', puzzle)  # Rendering must not remove it from the draft.

    def test_generated_grids_honor_the_chosen_size(self):
        for size in (4, 6, 10):
            puzzle = self.game.build({'words':'cat art', 'maze_size':str(size)}, self.lexicon)
            self.assertEqual(len(puzzle['grid']), size)
            self.assertTrue(all(len(row) == size for row in puzzle['grid']))
            self.assertTrue(self.game.check(puzzle, {'selections':[entry['cells'] for entry in puzzle['placements']]}, self.lexicon)[0])

    def test_invalid_paths_and_letters_are_rejected(self):
        cases = []
        for letter in ('', '1', 'AB', '<script>', None, 5):
            layout = custom_layout()
            layout['grid'][3][3] = letter
            cases.append(layout)
        layout = custom_layout()
        layout['grid'][0][0] = 'x'
        cases.append(layout)
        for layout in cases:
            with self.subTest(layout=layout), self.assertRaises(ValueError):
                self.build(layout)

    def test_malformed_layouts_and_sizes_are_rejected(self):
        for layout in (None, [], {}, {'grid':[]}, {'grid':['cats']*4, 'path':[]},
                       {'grid':[['a']*4]*3, 'path':[]}, {'grid':[['a']*11]*11, 'path':[]}):
            with self.subTest(layout=layout), self.assertRaises(ValueError):
                self.build(layout)
        with self.assertRaises(ValueError):
            self.game.build({'words':'cat art', 'maze_layout':'{'}, self.lexicon)
        for size in ('3', '11', 'bad', '0'):
            with self.assertRaises(ValueError):
                self.game.build({'words':'cat art', 'maze_size':size}, self.lexicon)
        with self.assertRaises(ValueError):
            self.game.build({'words':'crossword crossword crossword', 'maze_size':'4'}, self.lexicon)

    def test_uppercase_letters_are_normalized(self):
        layout = custom_layout()
        layout['grid'] = [[letter.upper() for letter in row] for row in layout['grid']]
        self.assertEqual(self.build(layout)['grid'], custom_layout()['grid'])

    def test_older_puzzles_still_play_without_a_saved_path(self):
        puzzle = self.build(custom_layout())
        del puzzle['path']
        self.assertTrue(self.game.check(puzzle, {'selections':[entry['cells'] for entry in custom_layout()['placements']]}, self.lexicon)[0])
        self.assertNotIn('placements', self.game.public(puzzle))


class MazePublishingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.app = create_app({'TESTING':True, 'SECRET_KEY':'maze-tests'}, instance_path=cls.directory.name)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def setUp(self):
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            for table in ('feedback','attempts','puzzles','users','login_failures'):
                db.execute(f'DELETE FROM {table}')
        self.client = self.app.test_client()
        self.post('/register', {'username':'maze_maker', 'password':'a-long-password'})

    def token(self, client=None):
        client = client or self.client
        client.get('/')
        with client.session_transaction() as session:
            return session['csrf']

    def post(self, route, data=None):
        return self.client.post(route, data={'csrf':self.token(), **(data or {})})

    def fields(self, layout=None):
        return {'kind':'maze', 'title':'My maze', 'description':'Follow the words.', 'words':'cat art',
                'maze_layout':json.dumps(layout or custom_layout()), 'maze_size':'4'}

    def puzzle(self):
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            db.row_factory = sqlite3.Row
            return db.execute('SELECT * FROM puzzles ORDER BY id DESC LIMIT 1').fetchone()

    def test_save_reload_publish_solve_and_republish(self):
        fields = self.fields()
        self.assertEqual(self.post('/studio/new', fields).status_code, 302)
        puzzle = self.puzzle()
        puzzle_id = puzzle['id']
        self.assertEqual(json.loads(puzzle['draft'])['grid'], custom_layout()['grid'])
        saved = json.loads(puzzle['fields'])
        saved_layout = json.loads(saved['maze_layout'])
        self.assertEqual(saved_layout['grid'], custom_layout()['grid'])
        self.assertEqual(saved_layout['path'], custom_layout()['path'])
        self.assertEqual(saved_layout['endpoint_mode'], 'marked')
        self.assertEqual(saved_layout['finish'], [2,1])
        page = self.client.get(f'/studio/{puzzle_id}/edit').get_data(as_text=True)
        self.assertIn('maze-layout', page)
        self.assertIn('maze-editor.js', page)
        self.assertIn('Place words', page)
        self.post(f'/studio/{puzzle_id}/publish')
        player = self.app.test_client()
        token = self.token(player)
        response = player.post(f'/puzzles/{puzzle_id}/check', json={'answer':{'selections':[entry['cells'] for entry in custom_layout()['placements']]}, 'version':1}, headers={'X-CSRF-Token':token})
        self.assertTrue(response.json['solved'])
        public_page = player.get(f'/puzzles/{puzzle_id}').get_data(as_text=True)
        self.assertNotIn('&#34;path&#34;', public_page)
        self.assertEqual(player.get(f'/studio/{puzzle_id}/edit').status_code, 302)
        # Changing filler letters should not affect the live edition until republished.
        changed = copy.deepcopy(custom_layout())
        changed['grid'][3][3] = 'z'
        self.post(f'/studio/{puzzle_id}/edit', self.fields(changed))
        puzzle = self.puzzle()
        self.assertEqual(json.loads(puzzle['published'])['grid'][3][3], 's')
        self.assertEqual(json.loads(puzzle['draft'])['grid'][3][3], 'z')
        self.post(f'/studio/{puzzle_id}/publish')
        self.assertEqual(json.loads(self.puzzle()['published'])['grid'][3][3], 'z')

    def test_invalid_edit_does_not_replace_saved_draft(self):
        self.post('/studio/new', self.fields())
        puzzle = self.puzzle()
        fields = self.fields()
        fields['maze_layout'] = json.dumps({'grid':[['x']*4 for _ in range(4)], 'path':[]})
        response = self.post(f"/studio/{puzzle['id']}/edit", fields)
        self.assertEqual(response.status_code, 200)
        self.assertIn('No connected overlapping word network fits', response.get_data(as_text=True))
        self.assertEqual(self.puzzle()['draft'], puzzle['draft'])
        self.assertIn('maze-layout', response.get_data(as_text=True))

    def test_legacy_draft_grid_is_available_for_repair(self):
        self.post('/studio/new', self.fields())
        puzzle = self.puzzle()
        legacy = json.loads(puzzle['draft'])
        del legacy['path']
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            db.execute('UPDATE puzzles SET draft=?,fields=? WHERE id=?', (json.dumps(legacy),json.dumps({'kind':'maze','words':'cat art'}),puzzle['id']))
        page = self.client.get(f"/studio/{puzzle['id']}/edit").get_data(as_text=True)
        self.assertIn('&#34;path&#34;: []', page)
        self.assertIn('&#34;grid&#34;', page)


if __name__ == '__main__':
    unittest.main()
