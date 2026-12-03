"""Only straight words sharing actual letter tiles count as a word maze."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from wordplay_builder import create_app
from wordplay_builder.games import Lexicon, default_registry
from wordplay_builder.games.maze_tools import check_network, inspect_maze, place_words, populate_maze, straight_word

ROOT = Path(__file__).resolve().parent.parent


def board():
    return {'grid':[list('catx'),list('xrxx'),list('xtxx'),list('xxxx')],
            'endpoint_mode':'marked','start':[0,0],'finish':[2,1]}


class MazeToolsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lexicon = Lexicon(ROOT/'data/words.txt', ROOT/'data/extra_words.txt')
        cls.game = default_registry()['maze']

    def test_empty_board_and_targets_have_specific_messages(self):
        layout = {'grid':[['']*4 for _ in range(4)]}
        report = inspect_maze('cat art',layout,self.lexicon)
        self.assertEqual(report['empty_cells'],16)
        self.assertTrue(all(item['status'] == 'missing' for item in report['word_results']))
        self.assertEqual(report['route'],'missing')
        self.assertIn('completely empty',report['messages'][0])
        self.assertTrue(any('No target words yet' in line for line in inspect_maze('',layout,self.lexicon)['messages']))

    def test_bending_backwards_upwards_diagonal_and_wrapping_words_fail(self):
        grids = [
            [list('caxx'),list('xtxx'),list('xrxx'),list('xxxx')],  # CAT turns
            [list('tacx'),list('xxxx'),list('xxxx'),list('xxxx')],  # reversed
            [list('txxx'),list('axxx'),list('cxxx'),list('xxxx')],  # upwards
            [list('cxxx'),list('xaxx'),list('xxtx'),list('xxxx')],  # diagonal
            [list('xxca'),list('txxx'),list('xxxx'),list('xxxx')],  # wraps rows
        ]
        for grid in grids:
            with self.subTest(grid=grid):
                report = inspect_maze('cat art',{'grid':grid},self.lexicon)
                self.assertEqual(report['word_results'][0]['status'],'missing')
                self.assertFalse(report['valid'])

    def test_words_present_but_not_overlapping_are_invalid(self):
        layout = {'grid':[list('catx'),list('xxxx'),list('artx'),list('xxxx')]}
        report = inspect_maze('cat art',layout,self.lexicon)
        self.assertTrue(all(item['status'] == 'present' for item in report['word_results']))
        self.assertFalse(report['valid'])
        self.assertEqual(report['route'],'missing')

    def test_interior_letter_overlaps_and_endpoints_are_valid(self):
        report = inspect_maze('cat art',board(),self.lexicon)
        self.assertTrue(report['valid'])
        puzzle = self.game.build({'words':'cat art','maze_layout':json.dumps(board())},self.lexicon)
        self.assertEqual(puzzle['start'],[0,0])
        self.assertEqual(puzzle['finish'],[2,1])
        answer = {'selections':[entry['cells'] for entry in report['placements']]}
        self.assertTrue(self.game.check(puzzle,answer,self.lexicon)[0])

    def test_both_words_can_overlap_at_their_interior_letters(self):
        layout = {'grid':[list('xhxx'),list('catx'),list('xtxx'),list('xxxx')]}
        report = inspect_maze('cat hat',layout,self.lexicon)
        self.assertTrue(report['valid'])  # A is in the middle of both CAT and HAT.
        cells = [entry['cells'][1] for entry in report['placements']]
        self.assertEqual(cells[0],cells[1])

    def test_all_words_must_belong_to_one_network(self):
        grid = [['x']*6 for _ in range(6)]
        for r,c,word,down in ((0,0,'cat',False),(0,1,'art',True),(4,3,'dog',False),(3,4,'top',True)):
            for i,ch in enumerate(word): grid[r+(i if down else 0)][c+(0 if down else i)] = ch
        report = inspect_maze('cat art dog top',{'grid':grid},self.lexicon)
        self.assertTrue(all(item['status'] == 'present' for item in report['word_results']))
        self.assertFalse(report['valid'])

    def test_marked_endpoints_and_hidden_privacy(self):
        layout = board()
        layout['finish'] = [3,3]
        self.assertFalse(inspect_maze('cat art',layout,self.lexicon)['valid'])
        layout['endpoint_mode'] = 'hidden'
        report = inspect_maze('cat art',layout,self.lexicon)
        self.assertTrue(report['valid'])
        puzzle = self.game.build({'words':'cat art','maze_layout':json.dumps(layout)},self.lexicon)
        for key in ('start','finish','path','placements'):
            self.assertNotIn(key,self.game.public(puzzle))
        answer = {'selections':[entry['cells'] for entry in report['placements']]}
        self.assertTrue(self.game.check(puzzle,answer,self.lexicon)[0])

    def test_auto_fill_preserves_letters_and_generates_straight_overlaps(self):
        for size in (4,6,10):
            layout = {'grid':[['']*size for _ in range(size)],'endpoint_mode':'marked','start':[0,0],'finish':[2,1]}
            layout['grid'][size-1][size-1] = 'z'
            original = copy.deepcopy(layout)
            result = populate_maze('cat art',layout,self.lexicon)
            self.assertEqual(result['grid'][-1][-1],'z')
            self.assertEqual(layout,original)
            self.assertEqual(result['start'],[0,0])
            self.assertEqual(result['finish'],[2,1])
            self.assertTrue(inspect_maze('cat art',result,self.lexicon)['valid'])
            for entry in result['placements']:
                self.assertEqual(straight_word(result['grid'],entry['cells']),entry['word'])

    def test_generation_handles_bridge_words_later_in_the_list(self):
        # CAT and DOG do not intersect each other; CARTOON bridges both words.
        result = populate_maze('cat dog cartoon',{'grid':[['']*8 for _ in range(8)]},self.lexicon)
        self.assertTrue(inspect_maze('cat dog cartoon',result,self.lexicon)['valid'])

    def test_impossible_words_constraints_and_long_words_keep_board(self):
        for words,layout in (
            ('cat dog',{'grid':[['']*4 for _ in range(4)]}),
            ('cat art',{'grid':[['x']*4 for _ in range(4)]}),
            ('crossword word',{'grid':[['']*4 for _ in range(4)]}),
        ):
            before = copy.deepcopy(layout)
            with self.assertRaises(ValueError): populate_maze(words,layout,self.lexicon)
            self.assertEqual(layout,before)

    def test_player_cannot_bypass_rules_or_reuse_a_word(self):
        puzzle = self.game.build({'words':'cat art','maze_layout':json.dumps(board())},self.lexicon)
        correct = [entry['cells'] for entry in puzzle['placements']]
        for selections in ([],correct[:1],[correct[0],correct[0]],[list(reversed(correct[0])),correct[1]],['bad'],[[[True,0],[0,1],[0,2]],correct[1]]):
            self.assertFalse(self.game.check(puzzle,{'selections':selections},self.lexicon)[0])
        self.assertFalse(self.game.check(puzzle,[[0,0],[0,1],[0,2]],self.lexicon)[0])

    def test_search_budget_is_reported_as_uncertain(self):
        result,exhausted = place_words([['']*4 for _ in range(4)],['cat','art'],fill=True,limit=1)
        self.assertIsNone(result)
        self.assertTrue(exhausted)

    def test_invalid_word_count_duplicates_and_endpoint_values(self):
        for words in ('cat','cat cat','cat '*9,'zzzzzzzx art'):
            with self.assertRaises(ValueError): populate_maze(words,board(),self.lexicon)
        for cell in ([99,0],[True,0],'bad'):
            layout = board(); layout['start'] = cell
            with self.assertRaises(ValueError): inspect_maze('cat art',layout,self.lexicon)
        layout = board(); layout['start'] = layout['finish']
        with self.assertRaises(ValueError): inspect_maze('cat art',layout,self.lexicon)

    def test_old_published_trails_remain_playable(self):
        legacy = {'words':['cat','dog'],'grid':[list('catx'),list('xxdx'),list('xgox'),list('xxxx')],'start':[0,0]}
        path = [[0,0],[0,1],[0,2],[1,2],[2,2],[2,1]]
        self.assertTrue(self.game.check(legacy,path,self.lexicon)[0])
        self.assertFalse(inspect_maze('cat dog',legacy,self.lexicon)['valid'])


class MazeToolRoutesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.app = create_app({'TESTING':True,'SECRET_KEY':'maze-route-test'},instance_path=cls.directory.name)

    @classmethod
    def tearDownClass(cls): cls.directory.cleanup()

    def setUp(self):
        self.client = self.app.test_client()
        self.client.get('/')
        with self.client.session_transaction() as session: self.csrf = session['csrf']
        self.client.post('/register',data={'csrf':self.csrf,'username':'tools_user','password':'long-test-password'})
        self.client.post('/login',data={'csrf':self.csrf,'username':'tools_user','password':'long-test-password'})
        self.client.get('/')
        with self.client.session_transaction() as session: self.csrf = session['csrf']

    def test_tool_auth_csrf_and_diagnostics(self):
        payload = {'words':'cat art','layout':board()}
        self.assertEqual(self.app.test_client().post('/studio/maze/tools',json=payload).status_code,400)
        self.assertEqual(self.client.post('/studio/maze/tools',json=payload).status_code,400)
        result = self.client.post('/studio/maze/tools',json=payload,headers={'X-CSRF-Token':self.csrf})
        self.assertTrue(result.json['valid'])
        self.assertEqual(result.json['route'],'connected')

    def test_populate_publish_hidden_player_and_solve(self):
        payload = {'action':'populate','words':'cat art','layout':{'grid':[['']*4 for _ in range(4)],'endpoint_mode':'hidden'}}
        result = self.client.post('/studio/maze/tools',json=payload,headers={'X-CSRF-Token':self.csrf})
        self.assertTrue(result.json['valid'])
        response = self.client.post('/studio/new',data={'csrf':self.csrf,'kind':'maze','title':'Hidden endpoints','words':'cat art','maze_layout':json.dumps(result.json['layout'])})
        puzzle_id = int(response.location.split('/')[2])
        self.client.post(f'/studio/{puzzle_id}/publish',data={'csrf':self.csrf})
        page = self.client.get(f'/puzzles/{puzzle_id}').get_data(as_text=True)
        self.assertIn('Find your own start and finish',page)
        for key in ('start','finish','path','placements'):
            self.assertNotIn('&#34;'+key+'&#34;',page)
        answer = {'selections':[entry['cells'] for entry in result.json['layout']['placements']]}
        result = self.client.post(f'/puzzles/{puzzle_id}/check',json={'answer':answer,'version':1},headers={'X-CSRF-Token':self.csrf})
        self.assertTrue(result.json['solved'])


if __name__ == '__main__': unittest.main()
