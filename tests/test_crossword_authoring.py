"""Board-derived clues, private unfinished drafts, and complete published crosswords."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from wordplay_builder import create_app
from wordplay_builder.games import Lexicon, default_registry
from wordplay_builder.games.crossword_tools import analyze_layout, to_layout

ROOT = Path(__file__).resolve().parent.parent


def word_square():
    return {'grid':[list('cat'),list('are'),list('ten')], 'clues':{
        'across:0:0':'A pet that purrs', 'across:1:0':'Plural form of be', 'across:2:0':'Two times five',
        'down:0:0':'A feline', 'down:0:1':'They ___ here', 'down:0:2':'Number after nine'}}


class CrosswordBoardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.words = Lexicon(ROOT/'data/words.txt',ROOT/'data/extra_words.txt')
        cls.game = default_registry()['crossword']

    def test_all_slots_are_derived_and_numbered_from_the_board(self):
        report = analyze_layout(word_square(),self.words)
        self.assertTrue(report['valid'],report['errors'])
        self.assertEqual(len(report['slots']),6)
        across = [slot for slot in report['slots'] if slot['direction'] == 'across']
        self.assertEqual([slot['number'] for slot in across],[1,4,5])
        self.assertEqual([slot['word'] for slot in across],['cat','are','ten'])
        self.assertEqual([slot['number'] for slot in report['slots'] if slot['direction'] == 'down'],[1,2,3])

    def test_block_toggle_changes_the_slots_and_preserves_clue_keys(self):
        layout = word_square()
        layout['grid'][1][1] = None
        report = analyze_layout(layout,self.words)
        self.assertTrue(report['valid'],report['errors'])
        self.assertEqual(len(report['slots']),4)
        self.assertNotIn('across:1:0',[slot['key'] for slot in report['slots']])
        layout['grid'][1][1] = 'r'
        report = analyze_layout(layout,self.words)
        self.assertEqual(len(report['slots']),6)
        self.assertEqual(next(slot for slot in report['slots'] if slot['key'] == 'across:1:0')['clue'],'Plural form of be')

    def test_blank_missing_clues_and_unknown_words_are_not_ready(self):
        for change in ('blank','clue','unknown'):
            layout = word_square()
            if change == 'blank': layout['grid'][0][0] = ''
            if change == 'clue': layout['clues']['across:0:0'] = ''
            if change == 'unknown': layout['grid'][0] = list('zzz')
            report = analyze_layout(layout,self.words)
            self.assertFalse(report['valid'])
            self.assertFalse(report['draft']['ready'])
            draft = self.game.build({'crossword_layout':json.dumps(layout)},self.words)
            self.assertFalse(draft['ready'])
            self.assertFalse(self.game.check(draft,{},self.words)[0])

    def test_no_words_isolated_cells_and_disconnected_islands(self):
        for grid in ([[None]*3 for _ in range(3)], [['a',None,None],[None,None,None],[None,None,None]], [list('cat'),[None]*3,list('ten')]):
            report = analyze_layout({'grid':grid,'clues':{}},self.words)
            self.assertFalse(report['valid'])
            self.assertTrue(report['errors'])

    def test_malformed_layouts_and_clues_are_rejected(self):
        cases = [None,[],{}, {'grid':[]}, {'grid':[['a']*3]*2}, {'grid':[['a']*26]*3},
                 {'grid':[['a']*3,['a']*4,['a']*3]}, {'grid':[['a','bc','a']]*3},
                 {'grid':[['a',False,'a']]*3}, {'grid':[['a']*3]*3,'clues':[]},
                 {'grid':[['a']*3]*3,'clues':{'across:0:0':'x'*201}}]
        for layout in cases:
            with self.subTest(layout=layout),self.assertRaises(ValueError): analyze_layout(layout,self.words)
        with self.assertRaises(ValueError): self.game.build({'crossword_layout':'{'},self.words)

    def test_generated_crosswords_can_be_opened_in_the_board_editor(self):
        old = self.game.build({'entries':'CAT | Feline\nCAR | Vehicle\nART | Creativity'},self.words)
        layout = to_layout(old)
        self.assertGreaterEqual(len(layout['grid']),3)
        self.assertGreaterEqual(len(layout['grid'][0]),3)
        self.assertTrue(analyze_layout(layout,self.words)['valid'])
        rebuilt = self.game.build({'crossword_layout':json.dumps(layout)},self.words)
        answer = {f'{r},{c}':letter for r,row in enumerate(rebuilt['grid']) for c,letter in enumerate(row) if letter is not None}
        self.assertTrue(self.game.check(rebuilt,answer,self.words)[0])
        public = self.game.public(rebuilt)
        self.assertNotIn('grid',public)
        self.assertTrue(all('word' not in entry for entry in public['entries']))


class CrosswordPublishingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.app = create_app({'TESTING':True,'SECRET_KEY':'crossword-test'},instance_path=cls.directory.name)

    @classmethod
    def tearDownClass(cls): cls.directory.cleanup()

    def setUp(self):
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            for table in ('feedback','attempts','puzzles','users','login_failures'): db.execute(f'DELETE FROM {table}')
        self.client = self.app.test_client()
        self.post('/register',{'username':'board_maker','password':'long-test-password'})

    def token(self,client=None):
        client = client or self.client
        client.get('/')
        with client.session_transaction() as session: return session['csrf']

    def post(self,path,data=None):
        return self.client.post(path,data={'csrf':self.token(),**(data or {})})

    def latest(self):
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            db.row_factory = sqlite3.Row
            return db.execute('SELECT * FROM puzzles ORDER BY id DESC LIMIT 1').fetchone()

    def fields(self,layout):
        return {'kind':'crossword','title':'A word square','description':'Try this board.','crossword_layout':json.dumps(layout)}

    def test_incomplete_drafts_save_but_cannot_publish(self):
        layout = {'grid':[['']*3 for _ in range(3)],'clues':{}}
        response = self.post('/studio/new',{**self.fields(layout),'intent':'save'})
        puzzle = self.latest()
        self.assertIn(f"/studio/{puzzle['id']}/edit",response.location)
        self.assertFalse(json.loads(puzzle['draft'])['ready'])
        self.post(f"/studio/{puzzle['id']}/publish")
        self.assertIsNone(self.latest()['published'])
        self.assertEqual(self.app.test_client().get(f"/puzzles/{puzzle['id']}").status_code,404)
        page = self.client.get(f"/studio/{puzzle['id']}/preview").get_data(as_text=True)
        self.assertIn('This draft still needs letters or clues',page)

    def test_board_clues_reload_publish_play_and_edit_snapshot(self):
        self.post('/studio/new',self.fields(word_square()))
        puzzle = self.latest(); pid = puzzle['id']
        fields = json.loads(puzzle['fields'])
        self.assertEqual(json.loads(fields['crossword_layout']),word_square())
        page = self.client.get(f'/studio/{pid}/edit').get_data(as_text=True)
        self.assertIn('crossword-editor.js',page)
        self.assertIn('crossword-author-grid',page)
        self.assertIn('A pet that purrs',page)
        self.post(f'/studio/{pid}/publish')
        player = self.app.test_client()
        token = self.token(player)
        answer = {f'{r},{c}':letter for r,row in enumerate(word_square()['grid']) for c,letter in enumerate(row)}
        response = player.post(f'/puzzles/{pid}/check',json={'version':1,'answer':answer},headers={'X-CSRF-Token':token})
        self.assertTrue(response.json['solved'])
        changed = word_square(); changed['clues']['across:0:0'] = ''
        self.post(f'/studio/{pid}/edit',self.fields(changed))
        self.post(f'/studio/{pid}/publish')
        self.assertEqual(self.latest()['version'],1)
        self.assertIn('A pet that purrs',player.get(f'/puzzles/{pid}').get_data(as_text=True))
        self.assertEqual(player.get(f'/studio/{pid}/edit').status_code,302)

    def test_tools_need_auth_and_csrf_and_do_not_expose_answers_publicly(self):
        payload = {'layout':word_square()}
        self.assertEqual(self.client.post('/studio/crossword/tools',json=payload).status_code,400)
        guest = self.app.test_client(); token = self.token(guest)
        self.assertEqual(guest.post('/studio/crossword/tools',json=payload,headers={'X-CSRF-Token':token}).status_code,302)
        result = self.client.post('/studio/crossword/tools',json=payload,headers={'X-CSRF-Token':self.token()})
        self.assertTrue(result.json['valid'])
        self.assertEqual(len(result.json['slots']),6)
        payload = {'action':'generate','entries':'CAT | Feline\nCAR | Vehicle\nART | Creativity'}
        result = self.client.post('/studio/crossword/tools',json=payload,headers={'X-CSRF-Token':self.token()})
        self.assertTrue(result.json['valid'])
        self.assertIn('layout',result.json)


if __name__ == '__main__': unittest.main()
