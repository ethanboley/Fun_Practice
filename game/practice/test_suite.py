import ast
import glob
import io
import os
import pickle
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame as pg

import actions
from actions import (
    GameExit,
    ascci_fireworks,
    attack_timing_window,
    basic_player_prompt,
    define_xp_thresholds,
    dinput,
    display_health,
    dprint,
    get_validated_input,
)
from battle import Battle
from game_ui import bind_ui_context, get_ui, health_color, init_ui, shutdown_ui
from gui_windows import run_hospital_gui, run_marketplace_gui, run_point_allocation_gui
from misc import Hospital, Marketplace, Quit
from monsters import init_allies, init_doctors, init_enemies
from players import Fighter
from stages import HubMap
from story.book_1 import BookOne
from story.book_2 import BookTwo
from worlds import SaveLoad, ensure_player_attributes


class DummyWorld:
    number = 1
    name = 'Mainenkedren'


class TestDprintHeadlessAndEnvironments(unittest.TestCase):
    """Test dprint() in headless CLI mode across Windows and non-Windows envs."""

    def setUp(self):
        shutdown_ui()

    def test_empty_none_and_end_variants(self):
        buf = io.StringIO()
        with patch.object(sys, 'stdout', buf):
            dprint(None)
            dprint('', end=None)
            dprint('abc', speed=0.0, end=None)
            dprint('def', speed=0.0, end=' -> ')
            dprint('ghi', speed=-5.0, end='\n\n')
        out = buf.getvalue()
        self.assertEqual(out, '\nabcdef -> ghi\n\n')

    def test_all_tags_and_malformed_literal_brackets(self):
        buf = io.StringIO()
        text = (
            '[n]A[s:0.0]B[S]C[0.0]D[.001]E[w]'
            '[] [abc] [s:] [.] [1.2.3] [player]'
        )
        # Mock time.sleep so [w] (1.0s) executes instantly while verifying call
        with patch.object(sys, 'stdout', buf), patch('actions.time.sleep') as m_sleep:
            dprint(text, speed=0.0, end='')
        out = buf.getvalue()
        self.assertEqual(out, '\nABCDE[] [abc] [s:] [.] [1.2.3] [player]')
        sleep_args = [c.args[0] for c in m_sleep.call_args_list]
        self.assertIn(1.0, sleep_args)
        self.assertIn(0.001, sleep_args)

    def test_wrap_edge_cases_and_unbreakable_word(self):
        buf = io.StringIO()
        long_word = 'X' * 110
        text = (
            '   leading spaces\nsingle newline collapsed\n\n'
            'paragraph two with hyphenated-words-that-must-wrap-at-sixty-columns '
            f'[n]   after_tag_space {long_word}'
        )
        with patch.object(sys, 'stdout', buf):
            dprint(text, speed=0.0, wrap=True, end='')
        lines = buf.getvalue().split('\n')
        self.assertTrue(lines[0].startswith('leading spaces'))
        self.assertIn('', lines)  # double newline preserved
        self.assertTrue(any(line.startswith('after_tag_space') for line in lines))
        self.assertIn(long_word, buf.getvalue())

    def test_dialog_overrides_story_and_handles_none_end(self):
        buf = io.StringIO()
        with patch.object(sys, 'stdout', buf), patch('actions.time.sleep'):
            dprint('Hi, Bob! Wait?', story=True, dialog=(0.0, 0.0, None))
        self.assertEqual(buf.getvalue(), 'Hi, Bob! Wait?')

    def test_non_windows_msvcrt_missing_fallback(self):
        buf = io.StringIO()
        with (
            patch.object(sys, 'stdout', buf),
            patch.object(actions, 'msvcrt', None),
            patch('builtins.input', return_value='') as m_in,
        ):
            dprint('Wait[p]More[r]End', speed=0.0, story=True)
        self.assertEqual(buf.getvalue(), 'Wait\nMoreEnd\n\n')
        self.assertEqual(m_in.call_count, 3)

    def test_windows_multibyte_key_does_not_skip_but_enter_does(self):
        class FakeMsvcrt:
            def __init__(self, seq):
                self.seq = list(seq)

            def kbhit(self):
                return bool(self.seq)

            def getch(self):
                return self.seq.pop(0) if self.seq else b''

        # Arrow key prefix b'\xe0' + b'H' should be flushed, NOT trigger skip
        fake_arrow = FakeMsvcrt([b'\xe0', b'H'])
        buf = io.StringIO()
        with (
            patch.object(sys, 'stdout', buf),
            patch.object(actions, 'msvcrt', fake_arrow),
            patch('actions.time.sleep') as m_sleep,
        ):
            dprint('ABCD', speed=0.01, end='')
        self.assertEqual(fake_arrow.seq, [])
        self.assertEqual(m_sleep.call_count, 4)

        # Enter b'\r' on first char should skip delays on remaining chars
        fake_enter = FakeMsvcrt([b'\r'])
        buf2 = io.StringIO()
        with (
            patch.object(sys, 'stdout', buf2),
            patch.object(actions, 'msvcrt', fake_enter),
            patch('actions.time.sleep') as m_sleep2,
        ):
            dprint('ABCD', speed=0.01, end='')
        self.assertEqual(buf2.getvalue(), 'ABCD')
        self.assertEqual(m_sleep2.call_count, 1)


class TestDprintAndUIInPygame(unittest.TestCase):
    """Test dprint(), dinput(), display_health(), and GUI components under Pygame."""

    @classmethod
    def setUpClass(cls):
        cls.ui = init_ui()
        cls.xp_t = define_xp_thresholds()
        cls.pc = Fighter('Reyna', 'Female', 80, 15, 100, 5, 950, 50, agi=1)
        bind_ui_context(player=cls.pc, world=DummyWorld(), xp_thresholds=cls.xp_t)

    @classmethod
    def tearDownClass(cls):
        shutdown_ui()

    def test_sub_millisecond_timing_accuracy(self):
        t0 = time.perf_counter()
        dprint(('Z' * 100 + '\n') * 10, speed=0.0005, end='')
        elapsed = time.perf_counter() - t0
        self.assertGreaterEqual(elapsed, 0.45)
        self.assertLess(elapsed, 1.05)

    def test_longest_book_literal_with_skip(self):
        longest = ''
        for f in glob.glob('story/*.py'):
            with open(f, encoding='utf-8') as fh:
                tree = ast.parse(fh.read(), f)
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == 'dprint'
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                ):
                    if len(node.args[0].value) > len(longest):
                        longest = node.args[0].value
        self.assertGreater(len(longest), 3000)

        def post_skip():
            time.sleep(0.06)
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))

        threading.Thread(target=post_skip, daemon=True).start()
        t0 = time.perf_counter()
        dprint(longest, speed=0.04, wrap=True)
        self.assertLess(time.perf_counter() - t0, 1.0)

    def test_click_skip_and_story_pauses_and_requeued_keys(self):
        # Post a non-skip key (K_DOWN) followed by terminal click to skip
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_DOWN, mod=0, unicode=''))
        term_center = self.ui.terminal.rect.center
        pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=term_center))
        dprint('Hello[p]World', speed=0.02, story=True)
        # Non-skip K_DOWN must still be preserved in _pending_events
        evs = self.ui.poll_events()
        self.assertTrue(any(e.type == pg.KEYDOWN and e.key == pg.K_DOWN for e in evs))

    def test_double_enter_and_repeat_do_not_cascade_skip(self):
        # Extra Return / repeat Return / ui.wait skips must never cascade into the next dprint call
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r', repeat=1))
        t0 = time.perf_counter()
        dprint('Skip just this one', speed=0.04)
        self.assertLess(time.perf_counter() - t0, 0.15)

        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))
        self.ui.wait(0.05)

        t1 = time.perf_counter()
        dprint('Ten chars!', speed=0.04, end='')
        self.assertGreaterEqual(time.perf_counter() - t1, 0.34)

    def test_unicode_tabs_and_fireworks(self):
        dprint('Tab:\tUnicode: — █ … é', speed=0.0)
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))
        ascci_fireworks()

    def test_stress_1000_dprints_and_extreme_resizes(self):
        self.ui.terminal.lines.clear()
        for i in range(1000):
            dprint(f'Line {i}: [s:0.0]wrapped-stress-test-payload[n]', speed=0.0, wrap=True)
        self.assertLessEqual(len(self.ui.terminal.lines), 400)

        # Extreme small & large resizes
        for w, h in [(400, 300), (1920, 1080), (960, 760)]:
            pg.event.post(pg.event.Event(pg.VIDEORESIZE, w=w, h=h))
            self.ui.poll_events()
            self.ui.present(force=True)
            self.assertGreaterEqual(self.ui.terminal.max_cols, 32)
            self.assertGreaterEqual(self.ui.viewport_rect.height, 210)

        # Mouse wheel scroll bounds
        self.ui.terminal.scroll(50)
        self.assertGreater(self.ui.terminal.scroll_offset, 0)
        self.ui.terminal.scroll(-999)
        self.assertEqual(self.ui.terminal.scroll_offset, 0)

    def test_quit_during_dprint_raises_game_exit(self):
        pg.event.post(pg.event.Event(pg.QUIT))
        with self.assertRaises(GameExit):
            dprint('Wait forever[r]', speed=0.0)

    def test_dinput_editing_features_and_default(self):
        # Type 'Helo', Left, 'l', Home, '>', End, '!', Ctrl+Backspace, Enter -> '>Helo!'? Wait:
        # Let's test exact sequence: 'Abc', Left, 'X', Backspace -> 'Abc', Home, 'Z', Enter -> 'ZAbc'
        events = [
            pg.event.Event(pg.KEYDOWN, key=pg.K_a, mod=0, unicode='A'),
            pg.event.Event(pg.KEYDOWN, key=pg.K_b, mod=0, unicode='b'),
            pg.event.Event(pg.KEYDOWN, key=pg.K_c, mod=0, unicode='c'),
            pg.event.Event(pg.KEYDOWN, key=pg.K_LEFT, mod=0, unicode=''),
            pg.event.Event(pg.KEYDOWN, key=pg.K_x, mod=0, unicode='X'),
            pg.event.Event(pg.KEYDOWN, key=pg.K_BACKSPACE, mod=0, unicode='\b'),
            pg.event.Event(pg.KEYDOWN, key=pg.K_HOME, mod=0, unicode=''),
            pg.event.Event(pg.KEYDOWN, key=pg.K_z, mod=0, unicode='Z'),
            pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'),
        ]
        for ev in events:
            pg.event.post(ev)
        self.assertEqual(dinput('Prompt: ', speed=0.0), 'ZAbc')

        # Escape clears buffer; blank Enter returns default
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_a, mod=0, unicode='a'))
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE, mod=0, unicode=''))
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))
        self.assertEqual(dinput(default='fallback'), 'fallback')

    def test_display_health_all_bands_and_entities(self):
        for hp, expected_col in [
            (100, (0, 160, 10)),
            (40, (255, 200, 0)),
            (20, (255, 90, 0)),
            (5, (175, 0, 30)),
            (0, (60, 0, 180)),
            (150, (60, 0, 180)),
        ]:
            self.assertEqual(health_color(hp), expected_col)
            self.pc.hp = hp
            self.pc.maxhp = 100
            display_health(self.pc)
        self.pc.hp = 80
        self.pc.maxhp = 80

    def test_validated_input_and_basic_prompt(self):
        self.assertIsNone(get_validated_input('Empty:', []))

        class Opt:
            def __init__(self, name):
                self.name = name

        def pick_second():
            while not self.ui.terminal.option_rows:
                time.sleep(0.01)
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_2, mod=0, unicode='2'))

        threading.Thread(target=pick_second, daemon=True).start()
        self.assertEqual(get_validated_input('Choose:', [Opt('One'), Opt('Two')]), 2)

        def answer_prompt():
            while not (self.ui.terminal.waiting_continue or self.ui.terminal.option_rows):
                time.sleep(0.01)
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))
            while not self.ui.terminal.option_rows:
                time.sleep(0.01)
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))

        threading.Thread(target=answer_prompt, daemon=True).start()
        self.assertEqual(basic_player_prompt('Yes', 'No'), 1)

    def test_long_25_option_list_scrolls_and_selects(self):
        class Opt:
            def __init__(self, name):
                self.name = name

        opts = [Opt(f'Skill {i}') for i in range(1, 26)]
        observed = {}

        def drive_long_list():
            while not self.ui.terminal.option_rows or not self.ui.terminal.option_rects:
                time.sleep(0.01)
            # Initially option 1 must be visible at top of slice
            observed['first_visible'] = self.ui.terminal.option_rects[0][2]
            observed['scroll_start'] = self.ui.terminal.option_scroll
            # Wrap Up to option 25
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_UP, mod=0, unicode=''))
            time.sleep(0.05)
            observed['wrap_focus'] = self.ui.terminal.option_focus_idx
            observed['wrap_scroll'] = self.ui.terminal.option_scroll
            # Home back to option 1, then PageDown and select
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_HOME, mod=0, unicode=''))
            time.sleep(0.04)
            observed['home_scroll'] = self.ui.terminal.option_scroll
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_PAGEDOWN, mod=0, unicode=''))
            time.sleep(0.04)
            expected_num = self.ui.terminal.option_focus_idx + 1
            observed['expected_num'] = expected_num
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))

        threading.Thread(target=drive_long_list, daemon=True).start()
        chosen = get_validated_input('Add which skill', opts)
        self.assertEqual(observed['first_visible'], 1)
        self.assertEqual(observed['scroll_start'], 0)
        self.assertEqual(observed['wrap_focus'], 24)
        self.assertGreater(observed['wrap_scroll'], 0)
        self.assertEqual(observed['home_scroll'], 0)
        self.assertEqual(chosen, observed['expected_num'])


class TestFullGameIntegration(unittest.TestCase):
    """Integration checks for saves, HubMap, BattleStage, embedded GUIs, and Books."""

    @classmethod
    def setUpClass(cls):
        cls.ui = init_ui()
        cls.xp_t = define_xp_thresholds()
        cls.pc = Fighter('Reyna', 'Female', 80, 15, 100, 5, 950, 50, agi=1)
        cls.pc.allies.append(init_allies()[0])
        cls.world = DummyWorld()
        bind_ui_context(player=cls.pc, world=cls.world, xp_thresholds=cls.xp_t)

    @classmethod
    def tearDownClass(cls):
        shutdown_ui()

    def test_save_roundtrip_and_legacy_backfill(self):
        legacy = Fighter('Legacy', 'Male', 25, 3, 50, 2, 700, 10)
        del legacy.__dict__['mercy']
        ensure_player_attributes(legacy)
        self.assertEqual(legacy.mercy, 0)

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'test_save.pkl')
            with open(path, 'wb') as f:
                pickle.dump(legacy, f)
            with open(path, 'rb') as f:
                loaded = ensure_player_attributes(pickle.load(f))
            self.assertEqual(loaded.name, 'Legacy')
            self.assertEqual(loaded.world, 1)

    def test_enemies_doctors_and_book_chapters(self):
        enemies = init_enemies()
        doctors = init_doctors()
        self.assertTrue(all(e.maxhp == e.hp for e in enemies))
        self.assertTrue(all(d.maxhp == d.hp for d in doctors))

        b1 = BookOne(self.pc, self.xp_t)
        b2 = BookTwo(self.pc, self.xp_t)
        self.assertTrue(hasattr(b1, 'ch_0') and hasattr(b1, 'ch_32'))
        self.assertTrue(hasattr(b2, 'ch_0'))
        mons = b1.config_monsters({'slime': 2})
        self.assertEqual(len(mons), 2)
        self.assertEqual(mons[0].maxhp, 2)

    def test_hubmap_slide_and_battle_stage(self):
        hub = HubMap()
        opts = [
            Battle(self.pc, self.xp_t),
            Hospital('greentown hospital', 1),
            Marketplace('greentown market', 1, self.xp_t, self.world),
            SaveLoad(self.xp_t),
            Quit(),
        ]

        def drive_hub():
            while not hub._door_rects:
                time.sleep(0.01)
            pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=hub._door_rects[0][0].center))
            while hub.room != 'wilds' or not hub._active_pad_rects:
                time.sleep(0.01)
            time.sleep(0.03)
            b_rect = next(r for r, k in hub._active_pad_rects if k == 'battle')
            pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=b_rect.center))

        threading.Thread(target=drive_hub, daemon=True).start()
        chosen = hub.pick_action(opts, self.world)
        self.assertIsInstance(chosen, Battle)
        self.assertEqual(hub.room, 'wilds')

        mon = next(e for e in init_enemies() if not getattr(e, 'has_phases', False))
        mon.hp = 1
        mon.agi = 9999
        self.pc.auto_battle = False
        done = False

        def drive_battle():
            while not done:
                pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))
                time.sleep(0.03)

        threading.Thread(target=drive_battle, daemon=True).start()
        self.assertTrue(Battle(self.pc, self.xp_t).battle([mon]))
        done = True
        self.assertIsNone(self.ui.viewport_drawer)

    def test_embedded_gui_panels(self):
        def post_later(delay, events):
            def _fn():
                time.sleep(delay)
                for ev in events:
                    pg.event.post(ev)
            threading.Thread(target=_fn, daemon=True).start()

        post_later(0.45, [pg.event.Event(pg.KEYDOWN, key=pg.K_c, mod=0, unicode='c')])
        alloc = run_point_allocation_gui(self.pc)
        self.assertEqual(len(alloc), 6)

        hosp = Hospital('greentown hospital', 1)
        post_later(0.28, [pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE, mod=0, unicode='')])
        self.assertTrue(hosp.run(self.pc, self.world, self.xp_t))

        mkt = Marketplace('greentown market', 1, self.xp_t, self.world)
        post_later(0.28, [pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE, mod=0, unicode='')])
        self.assertTrue(mkt.run(self.pc, self.world, self.xp_t))

        mon = next(e for e in init_enemies() if not getattr(e, 'has_phases', False))
        post_later(0.12, [pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r')])
        hit = attack_timing_window(mon, self.pc)
        self.assertTrue(0 <= hit <= 1000)


class TestMapEditorAndCustomAssets(unittest.TestCase):
    """Test HubMap loading custom tileset, PNGs, solid collisions & N/S/E/W links."""

    def test_custom_assets_hub_loading_collisions_and_links(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            tiles_dir = os.path.join(tmp, 'tiles')
            sprites_dir = os.path.join(tmp, 'sprites')
            maps_dir = os.path.join(tmp, 'maps')
            os.makedirs(tiles_dir)
            os.makedirs(sprites_dir)
            os.makedirs(maps_dir)

            s_floor = pg.Surface((16, 16))
            s_floor.fill((40, 110, 60))
            s_wall = pg.Surface((16, 16))
            s_wall.fill((80, 90, 110))
            s_hero = pg.Surface((16, 16), pg.SRCALPHA)
            s_hero.fill((50, 200, 100, 255))
            pg.image.save(s_floor, os.path.join(tiles_dir, 'grass.png'))
            pg.image.save(s_wall, os.path.join(tiles_dir, 'wall.png'))
            pg.image.save(s_hero, os.path.join(sprites_dir, 'hero.png'))

            with open(os.path.join(tmp, 'tileset.json'), 'w', encoding='utf-8') as f:
                json.dump({
                    'tile_size': 16,
                    'assets': {
                        'grass': {'category': 'tile', 'solid': False, 'file': 'tiles/grass.png'},
                        'wall': {'category': 'tile', 'solid': True, 'file': 'tiles/wall.png'},
                        'hero': {'category': 'sprite', 'solid': False, 'file': 'sprites/hero.png'},
                    },
                }, f)

            grid_a = [['wall' if (x == 0 or y == 0) else 'grass' for x in range(24)] for y in range(11)]
            grid_b = [['grass' for _ in range(24)] for _ in range(11)]
            with open(os.path.join(maps_dir, 'world_1.json'), 'w', encoding='utf-8') as f:
                json.dump({
                    'world': 1,
                    'start_room': 'town',
                    'blocked_links': [],
                    'rooms': {
                        'town': {
                            'title': 'Custom Town',
                            'grid_pos': [2, 2],
                            'tiles': grid_a,
                            'triggers': [{'key': 'story', 'x': 10, 'y': 5}],
                        },
                        'north_field': {
                            'title': 'North Field',
                            'grid_pos': [2, 1],
                            'tiles': grid_b,
                            'triggers': [{'key': 'battle', 'x': 12, 'y': 5}],
                        },
                    },
                }, f)

            hub = HubMap(assets_dir=tmp)
            self.assertTrue(hub._load_custom_world(1))
            self.assertEqual(hub.room, 'town')
            self.assertEqual(hub._custom_neighbors('town').get('north'), 'north_field')
            self.assertTrue(hub._is_solid_virtual(4, 4, 'town'))
            self.assertFalse(hub._is_solid_virtual(10 * 16 + 8, 5 * 16 + 8, 'town'))

    def test_v2_submaps_and_warp_transitions(self):
        import json
        ui = init_ui()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tiles_dir = os.path.join(tmp, 'tiles')
                maps_dir = os.path.join(tmp, 'maps')
                os.makedirs(tiles_dir)
                os.makedirs(maps_dir)
                s_floor = pg.Surface((16, 16))
                s_floor.fill((40, 110, 60))
                pg.image.save(s_floor, os.path.join(tiles_dir, 'grass.png'))
                with open(os.path.join(tmp, 'tileset.json'), 'w', encoding='utf-8') as f:
                    json.dump({'tile_size': 16, 'assets': {'grass': {'category': 'tile', 'solid': False, 'file': 'tiles/grass.png'}}}, f)

                grid = [['grass' for _ in range(24)] for _ in range(11)]
                with open(os.path.join(maps_dir, 'world_1.json'), 'w', encoding='utf-8') as f:
                    json.dump({
                        'version': 2,
                        'world': 1,
                        'start_map': 'overworld',
                        'maps': {
                            'overworld': {
                                'start_room': 'town',
                                'blocked_links': [],
                                'rooms': {
                                    'town': {
                                        'title': 'Greentown',
                                        'grid_pos': [0, 0],
                                        'tiles': grid,
                                        'triggers': [],
                                        'warps': [{'id': 'w1', 'x': 8, 'y': 4, 'label': 'Stairs', 'target': {'world': 1, 'map': 'mkt', 'room': 'entry', 'x': 11, 'y': 9}}],
                                    },
                                },
                            },
                            'mkt': {
                                'start_room': 'entry',
                                'blocked_links': [],
                                'rooms': {
                                    'entry': {
                                        'title': 'Market Interior',
                                        'grid_pos': [10, -5],
                                        'tiles': grid,
                                        'triggers': [{'key': 'market', 'x': 12, 'y': 5}],
                                        'warps': [{'id': 'w2', 'x': 11, 'y': 9, 'label': 'Exit', 'target': {'world': 1, 'map': 'overworld', 'room': 'town', 'x': 8, 'y': 4}}],
                                    },
                                },
                            },
                        },
                    }, f)

                hub = HubMap(assets_dir=tmp)
                mkt_opt = Marketplace('greentown market', 1, define_xp_thresholds(), DummyWorld())

                def drive_warp():
                    while not hub._warp_rects:
                        time.sleep(0.01)
                    wr, _ = hub._warp_rects[0]
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=wr.center))
                    while hub.map_id != 'mkt' or not hub._active_pad_rects:
                        time.sleep(0.01)
                    time.sleep(0.04)
                    pr = next(r for r, k in hub._active_pad_rects if k == 'market')
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=pr.center))

                threading.Thread(target=drive_warp, daemon=True).start()
                chosen = hub.pick_action([mkt_opt, Quit()], DummyWorld())
                self.assertIsInstance(chosen, Marketplace)
                self.assertEqual(hub.map_id, 'mkt')
                self.assertEqual(hub.room, 'entry')
                self.assertEqual(hub._warp_latch, (1, 'mkt', 'entry', 11, 9))
        finally:
            shutdown_ui()

    def test_z_layers_and_safe_second_tile_transitions(self):
        """Z-layers composite transparently, resolve topmost solidity, and transitions spawn safely in the 2nd tile."""
        import json
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        shutdown_ui()
        from stages import HubMap, VIRT_COLS, VIRT_ROWS, VIRT_W, VIRT_H, VIRT_TILE
        try:
            ui = init_ui()
            with tempfile.TemporaryDirectory() as tmp:
                tiles_dir = os.path.join(tmp, 'tiles')
                maps_dir = os.path.join(tmp, 'maps')
                os.makedirs(tiles_dir)
                os.makedirs(maps_dir)

                def save_tile(name, rgba_fn):
                    surf = pg.Surface((16, 16), pg.SRCALPHA)
                    for y in range(16):
                        for x in range(16):
                            surf.set_at((x, y), rgba_fn(x, y))
                    pg.image.save(surf, os.path.join(tiles_dir, f'{name}.png'))

                save_tile('grass', lambda x, y: (0x10, 0x80, 0x10, 255))
                save_tile('water', lambda x, y: (0x10, 0x40, 0xc0, 255))
                save_tile('wall', lambda x, y: (0x80, 0x40, 0x20, 255))
                save_tile('bridge', lambda x, y: (0xc0, 0x90, 0x40, 255) if (y < 3 or y > 12) else (0, 0, 0, 0))
                save_tile('rock', lambda x, y: (0x70, 0x70, 0x80, 255) if (4 <= x <= 11 and 4 <= y <= 11) else (0, 0, 0, 0))

                with open(os.path.join(tmp, 'tileset.json'), 'w', encoding='utf-8') as f:
                    json.dump({
                        'tile_size': 16,
                        'assets': {
                            'grass': {'category': 'tile', 'solid': False, 'file': 'tiles/grass.png'},
                            'water': {'category': 'tile', 'solid': True, 'file': 'tiles/water.png'},
                            'wall': {'category': 'tile', 'solid': True, 'file': 'tiles/wall.png'},
                            'bridge': {'category': 'tile', 'solid': False, 'file': 'tiles/bridge.png'},
                            'rock': {'category': 'tile', 'solid': True, 'file': 'tiles/rock.png'},
                        },
                    }, f)

                def bordered_grid():
                    g = [['grass' for _ in range(VIRT_COLS)] for _ in range(VIRT_ROWS)]
                    for c in range(VIRT_COLS):
                        g[0][c] = 'wall'
                        g[VIRT_ROWS - 1][c] = 'wall'
                    for r in range(VIRT_ROWS):
                        g[r][0] = 'wall'
                        g[r][VIRT_COLS - 1] = 'wall'
                    return g

                g_start = bordered_grid()
                g_east = bordered_grid()
                # Make east room's border solid and block default 2nd-tile row 5 with water, leaving row 4 safe
                g_east[5][1] = 'water'
                # Place water on Z=0 at (8, 5) covered by walkable bridge on Z=1, plus solid rock on Z=1 at (10, 5)
                g_east[5][8] = 'water'
                l_east = [[None for _ in range(VIRT_COLS)] for _ in range(VIRT_ROWS)]
                l_east[5][8] = 'bridge'
                l_east[5][10] = 'rock'

                g_south = bordered_grid()
                # Leave row 1 col 12 blocked with water to test nearest 2nd-tile col adjustment
                g_south[1][VIRT_COLS // 2] = 'water'

                with open(os.path.join(maps_dir, 'world_1.json'), 'w', encoding='utf-8') as f:
                    json.dump({
                        'version': 2,
                        'world': 1,
                        'start_map': 'overworld',
                        'maps': {
                            'overworld': {
                                'start_room': 'start',
                                'blocked_links': [],
                                'rooms': {
                                    'start': {'title': 'Start', 'grid_pos': [0, 0], 'tiles': g_start, 'triggers': []},
                                    'east': {
                                        'title': 'East', 'grid_pos': [1, 0],
                                        'tiles': g_east, 'layers': [l_east], 'triggers': [],
                                    },
                                    'west': {'title': 'West', 'grid_pos': [-1, 0], 'tiles': bordered_grid(), 'triggers': []},
                                    'north': {'title': 'North', 'grid_pos': [0, -1], 'tiles': bordered_grid(), 'triggers': []},
                                    'south': {'title': 'South', 'grid_pos': [0, 1], 'tiles': g_south, 'triggers': []},
                                },
                            },
                        },
                    }, f)

                hub = HubMap(assets_dir=tmp)
                self.assertTrue(hub._load_custom_world(1))
                self.assertFalse(hub._collides_solid(hub.px, hub.py, 'start'))

                # Z-layer solidity: bridge on Z=1 over water on Z=0 is walkable; rock on Z=1 over grass is solid
                self.assertEqual(hub._tile_stack(hub._custom_world['rooms']['east'], 8, 5), ['water', 'bridge'])
                self.assertFalse(hub._collides_solid(8.5 / VIRT_COLS, 5.5 / VIRT_ROWS, 'east'))
                self.assertTrue(hub._collides_solid(10.5 / VIRT_COLS, 5.5 / VIRT_ROWS, 'east'))

                # Transparent pixel in Z=1 overlay reveals Z=0 base color underneath
                surf = pg.Surface((VIRT_W, VIRT_H))
                hub._render_custom_room(surf, pg.Rect(0, 0, VIRT_W, VIRT_H), 'east', {}, draw_player=False, record_interactive=False)
                self.assertEqual(surf.get_at((8 * VIRT_TILE + 8, 5 * VIRT_TILE + 8))[:3], (0x10, 0x40, 0xc0))
                self.assertEqual(surf.get_at((8 * VIRT_TILE + 8, 5 * VIRT_TILE + 1))[:3], (0xc0, 0x90, 0x40))

                # Slide East -> spawns in 2nd tile column (tx=1), avoiding solid water at (1, 5)
                hub._slide_transition(ui, {}, 'east', +1, 0)
                self.assertEqual(hub.room, 'east')
                self.assertEqual(int(hub.px * VIRT_COLS), 1)
                self.assertFalse(hub._collides_solid(hub.px, hub.py, 'east'))

                # Slide West -> spawns in 2nd tile column from right edge (tx=VIRT_COLS - 2)
                hub.room = 'start'
                hub._slide_transition(ui, {}, 'west', -1, 0)
                self.assertEqual(hub.room, 'west')
                self.assertEqual(int(hub.px * VIRT_COLS), VIRT_COLS - 2)
                self.assertFalse(hub._collides_solid(hub.px, hub.py, 'west'))

                # Slide South -> spawns in 2nd tile row from top (ty=1), shifting away from blocked water tile
                hub.room = 'start'
                hub._slide_transition(ui, {}, 'south', 0, +1)
                self.assertEqual(hub.room, 'south')
                self.assertEqual(int(hub.py * VIRT_ROWS), 1)
                self.assertFalse(hub._collides_solid(hub.px, hub.py, 'south'))

                # Slide North -> spawns in 2nd tile row from bottom (ty=VIRT_ROWS - 2)
                hub.room = 'start'
                hub._slide_transition(ui, {}, 'north', 0, -1)
                self.assertEqual(hub.room, 'north')
                self.assertEqual(int(hub.py * VIRT_ROWS), VIRT_ROWS - 2)
                self.assertFalse(hub._collides_solid(hub.px, hub.py, 'north'))
        finally:
            shutdown_ui()

    def test_unlabeled_dots_minimap_and_visited_filtering(self):
        """Triggers draw as unlabeled colored dots, inaccessible icons hide, and town minimap shows visited overworld rooms only."""
        import json
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        shutdown_ui()
        from misc import Hospital, Quit
        from players import Fighter
        from stages import HubMap, TRIGGER_STYLE, VIRT_COLS, VIRT_ROWS
        from worlds import ensure_player_attributes

        try:
            ui = init_ui()
            with tempfile.TemporaryDirectory() as tmp:
                tiles_dir = os.path.join(tmp, 'tiles')
                maps_dir = os.path.join(tmp, 'maps')
                os.makedirs(tiles_dir)
                os.makedirs(maps_dir)

                s_grass = pg.Surface((16, 16))
                s_grass.fill((30, 90, 45))
                pg.image.save(s_grass, os.path.join(tiles_dir, 'grass.png'))
                with open(os.path.join(tmp, 'tileset.json'), 'w', encoding='utf-8') as f:
                    json.dump({'tile_size': 16, 'assets': {'grass': {'category': 'tile', 'solid': False, 'file': 'tiles/grass.png'}}}, f)

                grid = [['grass' for _ in range(VIRT_COLS)] for _ in range(VIRT_ROWS)]
                with open(os.path.join(maps_dir, 'world_1.json'), 'w', encoding='utf-8') as f:
                    json.dump({
                        'version': 2,
                        'world': 1,
                        'start_map': 'overworld',
                        'maps': {
                            'overworld': {
                                'start_room': 'town',
                                'blocked_links': [],
                                'rooms': {
                                    'town': {
                                        'title': 'Town',
                                        'grid_pos': [0, 0],
                                        'tiles': grid,
                                        'triggers': [
                                            {'key': 'hospital', 'x': 5, 'y': 5},
                                            {'key': 'map', 'x': 15, 'y': 5},
                                            {'key': 'quit', 'x': 20, 'y': 8},
                                            {'key': 'gym', 'x': 8, 'y': 5},
                                        ],
                                        'warps': [{'id': 'w_dun', 'x': 10, 'y': 2, 'label': 'Cave', 'target': {'world': 1, 'map': 'dungeon', 'room': 'd1', 'x': 12, 'y': 5}}],
                                    },
                                    'wilds': {
                                        'title': 'Wilds',
                                        'grid_pos': [1, 0],
                                        'tiles': grid,
                                        'triggers': [{'key': 'battle', 'x': 10, 'y': 5}, {'key': 'hospital', 'x': 14, 'y': 5}],
                                        'warps': [],
                                    },
                                    'hidden_east': {
                                        'title': 'Unvisited East',
                                        'grid_pos': [2, 0],
                                        'tiles': grid,
                                        'triggers': [{'key': 'alchemy', 'x': 10, 'y': 5}],
                                        'warps': [],
                                    },
                                },
                            },
                            'dungeon': {
                                'start_room': 'd1',
                                'blocked_links': [],
                                'rooms': {
                                    'd1': {'title': 'Dark Dungeon', 'grid_pos': [0, 0], 'tiles': grid, 'triggers': [], 'warps': []},
                                },
                            },
                        },
                    }, f)

                pc = ensure_player_attributes(Fighter('Test', 'Male', 20, 5, 0, 1, 100, 5))
                self.assertEqual(pc.visited_rooms, {})

                class DummyWorld:
                    number = 1
                    world_name = 'Meadow'
                    def __init__(self, player):
                        self.pc = player

                wobj = DummyWorld(pc)
                hub = HubMap(assets_dir=tmp)
                self.assertTrue(hub._load_custom_world(1))

                # 1. Verify unlabeled colored dots & hidden inaccessible triggers ('gym' not in option_map)
                vp = pg.Rect(0, 0, 768, 352)
                surf = pg.Surface(vp.size)
                pad_rects = hub._render_custom_room(surf, vp, 'town', {'hospital': object(), 'map': object(), 'quit': object()}, draw_player=False)
                keys_rendered = {k for _, k in pad_rects}
                self.assertEqual(keys_rendered, {'hospital', 'map', 'quit'})
                self.assertNotIn('gym', keys_rendered)
                hosp_rect = next(r for r, k in pad_rects if k == 'hospital')
                self.assertEqual(surf.get_at(hosp_rect.center)[:3], TRIGGER_STYLE['hospital'][1])

                # 2. Verify visiting 'wilds' and warping to 'dungeon' keeps 'dungeon' and 'hidden_east' out of minimap
                hub._sync_visited(1, wobj)
                hub._mark_visited(1, 'overworld', 'town', wobj)
                hub._slide_transition(ui, {}, 'wilds', +1, 0)
                hub._mark_visited(1, 'overworld', 'wilds', wobj)
                self.assertTrue(hub._warp_transition(ui, {}, {'world': 1, 'map': 'dungeon', 'room': 'd1', 'x': 12, 'y': 5}))
                hub._mark_visited(1, hub.map_id, hub.room, wobj)
                vis_ow = hub._collect_minimap_rooms(1, True)
                self.assertEqual(set(vis_ow.keys()), {'town', 'wilds'})
                self.assertNotIn('hidden_east', vis_ow)
                self.assertNotIn('d1', vis_ow)

                # Warp back to town and test clicking Town Map dot, navigating to Wilds, closing, then Quit
                self.assertTrue(hub._warp_transition(ui, {}, {'world': 1, 'map': 'overworld', 'room': 'town', 'x': 12, 'y': 5}))
                opts = [Hospital('greentown hospital', 1), Quit()]

                def drive_map_and_quit():
                    while not hub._active_pad_rects:
                        time.sleep(0.01)
                    mr = next(r for r, k in hub._active_pad_rects if k == 'map')
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=mr.center))
                    while not getattr(hub, '_minimap_state', None) or not hub._minimap_state.get('buttons'):
                        time.sleep(0.01)
                    time.sleep(0.04)
                    # Navigate right to 'wilds' inside minimap, then close with Esc
                    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RIGHT, mod=0, unicode=''))
                    time.sleep(0.04)
                    self.assertEqual(hub._minimap_state['selected'], 'wilds')
                    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE, mod=0, unicode=''))
                    time.sleep(0.05)
                    qr = next(r for r, k in hub._active_pad_rects if k == 'quit')
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=qr.center))

                threading.Thread(target=drive_map_and_quit, daemon=True).start()
                chosen = hub.pick_action(opts, wobj)
                self.assertIsInstance(chosen, Quit)
                self.assertEqual(hub._minimap_state['visible_rooms'], {'town', 'wilds'})
                self.assertEqual(hub._minimap_state['legend_keys'], ['hospital', 'map', 'quit'])
                self.assertNotIn('battle', hub._minimap_state['legend_keys'])
                self.assertNotIn('gym', hub._minimap_state['legend_keys'])
        finally:
            shutdown_ui()

    def test_story_encounters_manual_conds_flee_and_spawns(self):
        """Chapter spawns, manual tile/link/trigger conditions, map_state restore, flee retention, and story handoff."""
        import json
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        shutdown_ui()
        from battle import Battle
        from monsters import Enemy
        from players import Fighter
        from stages import HubMap, VIRT_COLS, VIRT_ROWS, VIRT_W, VIRT_TILE
        from worlds import ensure_player_attributes

        try:
            ui = init_ui()
            with tempfile.TemporaryDirectory() as tmp:
                tiles_dir = os.path.join(tmp, 'tiles')
                maps_dir = os.path.join(tmp, 'maps')
                os.makedirs(tiles_dir)
                os.makedirs(maps_dir)
                for tid, col, alpha in [
                    ('grass', (30, 100, 45, 255), False),
                    ('wall', (70, 70, 80, 255), False),
                    ('rock', (120, 90, 60, 255), True),
                    ('flower', (240, 200, 60, 255), True),
                ]:
                    s = pg.Surface((16, 16), pg.SRCALPHA)
                    if alpha:
                        pg.draw.circle(s, col, (8, 8), 6)
                    else:
                        s.fill(col)
                    pg.image.save(s, os.path.join(tiles_dir, f'{tid}.png'))

                with open(os.path.join(tmp, 'tileset.json'), 'w', encoding='utf-8') as f:
                    json.dump({
                        'tile_size': 16,
                        'assets': {
                            'grass': {'category': 'tile', 'solid': False, 'file': 'tiles/grass.png'},
                            'wall': {'category': 'tile', 'solid': True, 'file': 'tiles/wall.png'},
                            'rock': {'category': 'tile', 'solid': True, 'file': 'tiles/rock.png'},
                            'flower': {'category': 'tile', 'solid': False, 'file': 'tiles/flower.png'},
                        },
                    }, f)

                grid = [['grass' for _ in range(VIRT_COLS)] for _ in range(VIRT_ROWS)]
                # Aesthetic unconditioned flower on Z=1 at (2, 2); manual conditioned solid rock on Z=1 at (23, 5) for max_p=0
                layer1 = [[None for _ in range(VIRT_COLS)] for _ in range(VIRT_ROWS)]
                layer1[2][2] = 'flower'
                layer1[5][23] = 'rock'

                with open(os.path.join(maps_dir, 'world_1.json'), 'w', encoding='utf-8') as f:
                    json.dump({
                        'version': 2,
                        'world': 1,
                        'start_map': 'overworld',
                        'maps': {
                            'overworld': {
                                'start_room': 'town',
                                'blocked_links': [],
                                'link_conds': {'prologue|town': {'min_p': 1}},
                                'rooms': {
                                    'town': {
                                        'title': 'Greentown',
                                        'grid_pos': [1, 0],
                                        'tiles': grid,
                                        'layers': [],
                                        'triggers': [{'key': 'hospital', 'x': 5, 'y': 5}],
                                        'warps': [],
                                    },
                                    'prologue': {
                                        'title': 'Forest Trail',
                                        'grid_pos': [0, 0],
                                        'tiles': grid,
                                        'layers': [layer1],
                                        'tile_conds': {'23,5,1': {'max_p': 0}},
                                        'triggers': [{'key': 'save', 'x': 4, 'y': 5, 'max_p': 0}],
                                        'warps': [],
                                        'story_events': [
                                            {'kind': 'spawn', 'x': 6, 'y': 5, 'ch': 0},
                                            {'kind': 'enemy', 'x': 8, 'y': 5, 'ch': 0, 'wave': 1, 'enemy': 'slime'},
                                            {'kind': 'enemy', 'x': 14, 'y': 5, 'ch': 0, 'wave': 1, 'enemy': 'brown worm'},
                                            {'kind': 'ambush', 'x': 12, 'y': 7, 'ch': 1, 'wave': 1},
                                        ],
                                    },
                                },
                            },
                        },
                    }, f)

                pc = ensure_player_attributes(Fighter('Hero', 'Male', 200, 99, 0, 1, 1000, 10))
                pc.progress = 0

                class DummyWorld:
                    number = 1
                    world_name = 'Meadow'
                    def __init__(self, player, hmap):
                        self.pc = player
                        self.hub_map = hmap

                hub = HubMap(assets_dir=tmp)
                wobj = DummyWorld(pc, hub)
                self.assertTrue(hub._load_custom_world(1, world_obj=wobj))
                # Spawns at ch=0 marker in prologue instead of default town
                self.assertEqual(hub.room, 'prologue')
                self.assertEqual(int(hub.px * VIRT_COLS), 6)

                # Aesthetic Z=1 flower stays regardless of progress; manual Z=1 rock hides when progress >= 1
                self.assertEqual(hub._tile_stack(hub._custom_world['rooms']['prologue'], 2, 2, progress=0), ['grass', 'flower'])
                self.assertEqual(hub._tile_stack(hub._custom_world['rooms']['prologue'], 2, 2, progress=5), ['grass', 'flower'])
                self.assertTrue(hub._is_solid_virtual(23 * VIRT_TILE + 8, 5 * VIRT_TILE + 8, 'prologue', progress=0))
                self.assertFalse(hub._is_solid_virtual(23 * VIRT_TILE + 8, 5 * VIRT_TILE + 8, 'prologue', progress=1))

                # Link prologue|town locked at progress=0, unlocked at progress=1
                self.assertEqual(hub._custom_neighbors('prologue', progress=0), {})
                self.assertEqual(hub._custom_neighbors('prologue', progress=1).get('east'), 'town')

                # Trigger with max_p=0 visible at progress=0, hidden at progress=1
                vp = pg.Rect(0, 0, 768, 352)
                surf = pg.Surface(vp.size)
                self.assertEqual(len(hub._render_custom_room(surf, vp, 'prologue', {'save': object()}, progress=0, draw_player=False)), 1)
                self.assertEqual(len(hub._render_custom_room(surf, vp, 'prologue', {'save': object()}, progress=1, draw_player=False)), 0)

                # Story encounter via Battle.battle hook: first flee (last_outcome=='ran' keeps slime!), then defeat both
                mon_slime = Enemy('slime', 1, 1, 1, 1, 1, 0, 1, 999, 0, 0, [1], 0)
                mon_worm = Enemy('brown worm', 1, 1, 1, 1, 1, 0, 1, 999, 0, 0, [1], 0)
                bat = Battle(pc, define_xp_thresholds())
                seen_collectives = []

                def fake_hook(**kwargs):
                    return hub.run_story_encounter(bat, pc, wobj, 0, 1, kwargs['mon_list'])

                bat.story_hook = fake_hook
                orig_battle = Battle.battle
                call_num = 0

                def scripted_map_fight(self_b, mon_list, dialog=None, collective=False, surprise=False, boss_dialog=None):
                    nonlocal call_num
                    if self_b._in_map_encounter:
                        call_num += 1
                        seen_collectives.append((mon_list[0].name, collective))
                        if call_num == 1:
                            self_b.last_outcome = 'ran'
                            return True
                        self_b.last_outcome = 'victory'
                        return True
                    return orig_battle(self_b, mon_list, dialog=dialog, collective=collective, surprise=surprise, boss_dialog=boss_dialog)

                def drive_encounters():
                    while not hub._active_enc_rects:
                        time.sleep(0.01)
                    # Click slime -> flee (call 1), click slime -> win (call 2), click brown worm -> win (call 3)
                    s_rect = next(r for r, e in hub._active_enc_rects if e['enemy'] == 'slime')
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=s_rect.center))
                    time.sleep(0.06)
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=s_rect.center))
                    time.sleep(0.06)
                    w_rect = next(r for r, e in hub._active_enc_rects if e['enemy'] == 'brown worm')
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=w_rect.center))

                with patch.object(Battle, 'battle', scripted_map_fight):
                    threading.Thread(target=drive_encounters, daemon=True).start()
                    # Invoke hook directly through Battle.battle flow (matching BookOne)
                    handled, alive = fake_hook(mon_list=[mon_slime, mon_worm])
                self.assertTrue(handled)
                self.assertTrue(alive)
                self.assertEqual(call_num, 3)
                self.assertEqual(seen_collectives, [('slime', False), ('slime', False), ('brown worm', False)])

                # Ambush marker at ch=1, wave=0 triggers collective=True fight
                def drive_ambush():
                    while not any(e['kind'] == 'ambush' for _, e in hub._active_enc_rects):
                        time.sleep(0.01)
                    a_rect = next(r for r, e in hub._active_enc_rects if e['kind'] == 'ambush')
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=a_rect.center))

                seen_collectives.clear()
                with patch.object(Battle, 'battle', scripted_map_fight):
                    threading.Thread(target=drive_ambush, daemon=True).start()
                    handled2, alive2 = hub.run_story_encounter(bat, pc, wobj, 1, 1, [mon_slime, mon_worm])
                self.assertTrue(handled2 and alive2)
                self.assertEqual(seen_collectives[-1][1], True)

                # Full BookOne.run() -> Battle.battle -> HubMap.run_story_encounter (1-based wave=1)
                from story.book_1 import BookOne
                pc.progress = 0
                bk = BookOne(pc, define_xp_thresholds())
                bk_calls = []
                bk_done = False

                def scripted_bk_fight(self_b, mon_list, dialog=None, collective=False, surprise=False, boss_dialog=None):
                    if self_b._in_map_encounter:
                        bk_calls.append(mon_list[0].name)
                        self_b.last_outcome = 'victory'
                        return True
                    return orig_battle(self_b, mon_list, dialog=dialog, collective=collective, surprise=surprise, boss_dialog=boss_dialog)

                def drive_book1_ch0():
                    # Enter advances zero_encounter; once encounters appear, click slime then brown worm, then Enter through zero_victory
                    while not hub._active_enc_rects and not bk_done:
                        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))
                        time.sleep(0.02)
                    if bk_done:
                        return
                    s_rect = next(r for r, e in hub._active_enc_rects if e['enemy'] == 'slime')
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=s_rect.center))
                    time.sleep(0.05)
                    w_rect = next(r for r, e in hub._active_enc_rects if e['enemy'] == 'brown worm')
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=w_rect.center))
                    while not bk_done:
                        time.sleep(0.03)
                        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode='\r'))

                with patch.object(Battle, 'battle', scripted_bk_fight), patch('story.book_1.time.sleep'):
                    threading.Thread(target=drive_book1_ch0, daemon=True).start()
                    try:
                        self.assertTrue(bk.run(pc, wobj))
                    finally:
                        bk_done = True
                self.assertEqual(set(bk_calls), {'slime', 'brown worm'})
                self.assertEqual(pc.progress, 1)

                # Saved map_state restores saved room when loading a fresh HubMap
                hub2 = HubMap(assets_dir=tmp)
                pc.map_state = {'world': 1, 'map': 'overworld', 'room': 'town', 'px': 12.5 / VIRT_COLS, 'py': 5.5 / VIRT_ROWS}
                wobj2 = DummyWorld(pc, hub2)
                self.assertTrue(hub2._load_custom_world(1, world_obj=wobj2))
                self.assertEqual(hub2.room, 'town')

                # Horizontal and vertical virtual-pixel speeds match cleanly
                from stages import VIRT_H
                class _KeyState:
                    def __init__(self, active):
                        self.active = active
                    def __getitem__(self, k):
                        return 1 if k == self.active else 0

                x0, y0 = hub2.px, hub2.py
                with patch('stages.pg.key.get_pressed', return_value=_KeyState(pg.K_d)):
                    hub2._step_hub_movement(ui, 0.05, True, {}, world_obj=wobj2, progress=1)
                dx_px = abs(hub2.px - x0) * VIRT_W
                x1, y1 = hub2.px, hub2.py
                with patch('stages.pg.key.get_pressed', return_value=_KeyState(pg.K_s)):
                    hub2._step_hub_movement(ui, 0.05, True, {}, world_obj=wobj2, progress=1)
                dy_px = abs(hub2.py - y1) * VIRT_H
                self.assertAlmostEqual(dx_px, dy_px, delta=0.5)
        finally:
            shutdown_ui()

    def test_optional_bonus_monsters_and_save_dot_reload(self):
        """Extra hidden monsters are optional; loading on a save dot moves to spawn marker or adjacent open tile."""
        import json
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        shutdown_ui()
        from battle import Battle
        from monsters import Enemy
        from players import Fighter
        from stages import HubMap, VIRT_COLS, VIRT_ROWS
        from worlds import ensure_player_attributes

        try:
            ui = init_ui()
            with tempfile.TemporaryDirectory() as tmp:
                tiles_dir = os.path.join(tmp, 'tiles')
                maps_dir = os.path.join(tmp, 'maps')
                os.makedirs(tiles_dir)
                os.makedirs(maps_dir)
                for tid, col in [('grass', (30, 100, 45, 255)), ('wall', (70, 70, 80, 255))]:
                    s = pg.Surface((16, 16), pg.SRCALPHA)
                    s.fill(col)
                    pg.image.save(s, os.path.join(tiles_dir, f'{tid}.png'))
                with open(os.path.join(tmp, 'tileset.json'), 'w', encoding='utf-8') as f:
                    json.dump({
                        'tile_size': 16,
                        'assets': {
                            'grass': {'category': 'tile', 'solid': False, 'file': 'tiles/grass.png'},
                            'wall': {'category': 'tile', 'solid': True, 'file': 'tiles/wall.png'},
                        },
                    }, f)

                grid = [['grass' for _ in range(VIRT_COLS)] for _ in range(VIRT_ROWS)]
                with open(os.path.join(maps_dir, 'world_1.json'), 'w', encoding='utf-8') as f:
                    json.dump({
                        'version': 2,
                        'world': 1,
                        'start_map': 'overworld',
                        'maps': {
                            'overworld': {
                                'start_room': 'town',
                                'blocked_links': [],
                                'rooms': {
                                    'ch0_start': {
                                        'title': 'Ch0 Start',
                                        'grid_pos': [0, 0],
                                        'tiles': grid,
                                        'layers': [],
                                        'triggers': [{'key': 'save', 'x': 17, 'y': 5}],
                                        'warps': [],
                                        'story_events': [
                                            {'kind': 'spawn', 'x': 11, 'y': 5, 'ch': 0},
                                            {'kind': 'enemy', 'x': 6, 'y': 5, 'ch': 0, 'wave': 1, 'enemy': 'brown worm'},
                                            {'kind': 'enemy', 'x': 14, 'y': 5, 'ch': 0, 'wave': 1, 'enemy': 'slime'},
                                        ],
                                    },
                                    'ch0_secret': {
                                        'title': 'Ch0 Secret',
                                        'grid_pos': [1, 0],
                                        'tiles': grid,
                                        'layers': [],
                                        'triggers': [],
                                        'warps': [],
                                        'story_events': [
                                            {'kind': 'enemy', 'x': 10, 'y': 5, 'ch': 0, 'wave': 1, 'enemy': 'slime'},
                                        ],
                                    },
                                    'town': {
                                        'title': 'Greentown',
                                        'grid_pos': [2, 0],
                                        'tiles': grid,
                                        'layers': [],
                                        'triggers': [{'key': 'save', 'x': 11, 'y': 9}],
                                        'warps': [],
                                        'story_events': [],
                                    },
                                },
                            },
                        },
                    }, f)

                class DummyWorld:
                    number = 1
                    world_name = 'Meadow'
                    def __init__(self, player, hmap):
                        self.pc = player
                        self.hub_map = hmap

                # 1. Bonus hidden slime in ch0_secret is optional: clearing 1 brown worm + 1 slime finishes wave
                pc = ensure_player_attributes(Fighter('Hero', 'Male', 200, 99, 0, 1, 1000, 10))
                pc.progress = 0
                hub = HubMap(assets_dir=tmp)
                wobj = DummyWorld(pc, hub)
                self.assertTrue(hub._load_custom_world(1, world_obj=wobj))
                bat = Battle(pc, define_xp_thresholds())
                mon_slime = Enemy('slime', 1, 1, 1, 1, 1, 0, 1, 999, 0, 0, [1], 0)
                mon_worm = Enemy('brown worm', 1, 1, 1, 1, 1, 0, 1, 999, 0, 0, [1], 0)
                fought = []

                def scripted_fight(self_b, mon_list, **kwargs):
                    fought.append(mon_list[0].name)
                    self_b.last_outcome = 'victory'
                    return True

                def drive_required_only():
                    while len(hub._active_enc_rects) < 2:
                        time.sleep(0.01)
                    w_r = next(r for r, e in hub._active_enc_rects if e['enemy'] == 'brown worm')
                    s_r = next(r for r, e in hub._active_enc_rects if e['enemy'] == 'slime')
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=w_r.center))
                    time.sleep(0.05)
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=s_r.center))

                with patch.object(Battle, 'battle', scripted_fight):
                    threading.Thread(target=drive_required_only, daemon=True).start()
                    handled, alive = hub.run_story_encounter(bat, pc, wobj, 0, 1, [mon_worm, mon_slime])
                self.assertTrue(handled and alive)
                self.assertEqual(set(fought), {'brown worm', 'slime'})

                # Undefeated optional bonus slime in ch0_secret persists on the map and in pc.bonus_encounters
                self.assertEqual(len(hub._bonus_encounters.get(1, [])), 1)
                self.assertEqual(len(pc.bonus_encounters), 1)
                bonus_entry = hub._bonus_encounters[1][0]
                self.assertEqual(bonus_entry['room'], 'ch0_secret')
                self.assertEqual(bonus_entry['enemy'], 'slime')

                # Navigating into ch0_secret shows the bonus slime, fleeing keeps it, victory removes it
                pc.progress = 1
                hub.room = 'ch0_secret'
                hub.px, hub.py = 2.5 / VIRT_COLS, 5.5 / VIRT_ROWS
                hub._enc_latch = None

                def drive_click_bonus():
                    while not hub._active_enc_rects:
                        time.sleep(0.01)
                    b_r = hub._active_enc_rects[0][0]
                    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=b_r.center))

                threading.Thread(target=drive_click_bonus, daemon=True).start()
                bonus_action = hub.pick_action([], world_obj=wobj)
                self.assertIsNotNone(bonus_action)
                self.assertTrue(callable(getattr(bonus_action, 'run', None)))

                def scripted_flee(self_b, mon_list, **kwargs):
                    self_b.last_outcome = 'ran'
                    return True

                with patch.object(Battle, 'battle', scripted_flee):
                    self.assertTrue(bonus_action.run(pc, wobj, define_xp_thresholds()))
                self.assertEqual(len(pc.bonus_encounters), 1)
                self.assertEqual(len(hub._bonus_encounters.get(1, [])), 1)

                with patch.object(Battle, 'battle', scripted_fight):
                    self.assertTrue(bonus_action.run(pc, wobj, define_xp_thresholds()))
                self.assertEqual(len(pc.bonus_encounters), 0)
                self.assertEqual(len(hub._bonus_encounters.get(1, [])), 0)

                # Range condition semantics: True = visible/open, False = hidden/blocked
                self.assertFalse(HubMap._cond_met({'min_p': 2, 'max_p': 13}, 1))
                self.assertTrue(HubMap._cond_met({'min_p': 2, 'max_p': 13}, 2))
                self.assertTrue(HubMap._cond_met({'min_p': 2, 'max_p': 13}, 7))
                self.assertTrue(HubMap._cond_met({'min_p': 2, 'max_p': 13}, 13))
                self.assertFalse(HubMap._cond_met({'min_p': 2, 'max_p': 13}, 14))

                # 2. Loading on save dot in ch0_start (with ch=0 spawn marker) relocates to spawn marker (11, 5)
                pc_save_ch0 = ensure_player_attributes(Fighter('Hero', 'Male', 200, 99, 0, 1, 1000, 10))
                pc_save_ch0.progress = 0
                pc_save_ch0.map_state = {'world': 1, 'map': 'overworld', 'room': 'ch0_start', 'px': 17.5 / VIRT_COLS, 'py': 5.5 / VIRT_ROWS}
                hub_ch0 = HubMap(assets_dir=tmp)
                wobj_ch0 = DummyWorld(pc_save_ch0, hub_ch0)
                self.assertTrue(hub_ch0._load_custom_world(1, world_obj=wobj_ch0))
                self.assertEqual(hub_ch0.room, 'ch0_start')
                self.assertEqual(int(hub_ch0.px * VIRT_COLS), 11)
                self.assertEqual(int(hub_ch0.py * VIRT_ROWS), 5)
                self.assertIsNone(hub_ch0._on_save_trigger(hub_ch0._custom_world['rooms']['ch0_start'], hub_ch0.px, hub_ch0.py, 0))

                # 3. Loading on save dot in town at progress=5 (no ch=5 spawn marker) moves to adjacent open tile in town
                pc_save_town = ensure_player_attributes(Fighter('Hero', 'Male', 200, 99, 0, 1, 1000, 10))
                pc_save_town.progress = 5
                pc_save_town.map_state = {'world': 1, 'map': 'overworld', 'room': 'town', 'px': 11.5 / VIRT_COLS, 'py': 9.5 / VIRT_ROWS}
                hub_town = HubMap(assets_dir=tmp)
                wobj_town = DummyWorld(pc_save_town, hub_town)
                self.assertTrue(hub_town._load_custom_world(1, world_obj=wobj_town))
                self.assertEqual(hub_town.room, 'town')
                tx, ty = int(hub_town.px * VIRT_COLS), int(hub_town.py * VIRT_ROWS)
                self.assertNotEqual((tx, ty), (11, 9))
                self.assertLessEqual(abs(tx - 11) + abs(ty - 9), 1)
                self.assertIsNone(hub_town._on_save_trigger(hub_town._custom_world['rooms']['town'], hub_town.px, hub_town.py, 5))
        finally:
            shutdown_ui()


if __name__ == '__main__':
    unittest.main(verbosity=2)
