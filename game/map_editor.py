import json
import os
import re
import sys
import pygame as pg


GAME_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(GAME_DIR, 'assets')
TILES_DIR = os.path.join(ASSETS_DIR, 'tiles')
SPRITES_DIR = os.path.join(ASSETS_DIR, 'sprites')
MAPS_DIR = os.path.join(ASSETS_DIR, 'maps')
AUDIO_DIR = os.path.join(ASSETS_DIR, 'audio')
TILESET_PATH = os.path.join(ASSETS_DIR, 'tileset.json')

TILE_SIZE = 16
ROOM_COLS = 24
ROOM_ROWS = 11

WIN_W = 1180
WIN_H = 760

BG_DARK = (18, 22, 32)
BG_PANEL = (28, 34, 48)
BG_CARD = (38, 46, 64)
BORDER = (72, 88, 120)
TEXT_MAIN = (236, 242, 250)
TEXT_MUTED = (152, 166, 190)
TEXT_GOLD = (246, 206, 90)
TEXT_CYAN = (104, 198, 242)
TEXT_GREEN = (76, 204, 128)
TEXT_RED = (224, 86, 92)
TEXT_PURPLE = (186, 120, 245)

DEFAULT_PALETTE = [
    (20, 24, 34), (242, 246, 252), (146, 160, 184), (72, 84, 108),
    (38, 114, 62), (62, 158, 86), (112, 194, 104), (168, 214, 118),
    (112, 76, 48), (156, 110, 72), (198, 152, 104), (232, 198, 146),
    (42, 92, 168), (68, 142, 218), (124, 196, 244), (238, 196, 72),
    (194, 58, 66), (234, 108, 84), (148, 84, 198), (218, 134, 224),
]

TRIGGER_TYPES = [
    ('story', 'Story', (232, 184, 56)),
    ('battle', 'Battle', (220, 62, 70)),
    ('hospital', 'Hospital', (72, 196, 120)),
    ('market', 'Market', (238, 142, 46)),
    ('gym', 'Gym', (82, 142, 236)),
    ('alchemy', 'Alchemy', (176, 104, 236)),
    ('save', 'Save/Load', (66, 206, 226)),
    ('map', 'Town Map', (242, 118, 192)),
    ('quit', 'Quit', (148, 158, 176)),
]

WARP_STYLES = [
    ('stairs', 'Stairs'),
    ('cave', 'Cave'),
    ('door', 'Door'),
    ('portal', 'Portal'),
]


def _load_enemy_names() -> list[str]:
    """Load canonical enemy names from monsters.py for Story placement."""
    try:
        pdir = os.path.join(GAME_DIR, 'practice')
        if pdir not in sys.path:
            sys.path.insert(0, pdir)
        from monsters import init_enemies
        return [e.name for e in init_enemies() if e.name != 'test_boss']
    except Exception:
        return [
            'brown worm', 'slime', 'windworm', 'cykloone', 'greedy badger',
            'frenzy boar', 'field wolf', 'small kobold', 'Illfang',
        ]


def ensure_asset_dirs() -> None:
    """Create the shared game/assets directory tree if missing."""
    for d in (ASSETS_DIR, TILES_DIR, SPRITES_DIR, MAPS_DIR, AUDIO_DIR):
        os.makedirs(d, exist_ok=True)


def _blank_surface() -> pg.Surface:
    return pg.Surface((TILE_SIZE, TILE_SIZE), pg.SRCALPHA)


def _make_starter_surfaces() -> dict[str, tuple[pg.Surface, dict]]:
    """Build clean starter 16x16 pixel tiles and hero sprite."""
    items: dict[str, tuple[pg.Surface, dict]] = {}

    def _fill_pattern(base, speck1, speck2):
        s = _blank_surface()
        s.fill(base)
        for y in range(TILE_SIZE):
            for x in range(TILE_SIZE):
                if (x * 7 + y * 13) % 19 == 0:
                    s.set_at((x, y), speck1)
                elif (x * 11 + y * 5) % 23 == 0:
                    s.set_at((x, y), speck2)
        return s

    items['grass'] = (
        _fill_pattern((36, 108, 60), (54, 146, 80), (26, 82, 44)),
        {'category': 'tile', 'solid': False, 'file': 'tiles/grass.png'},
    )
    items['stone'] = (
        _fill_pattern((56, 66, 84), (74, 86, 108), (42, 50, 66)),
        {'category': 'tile', 'solid': False, 'file': 'tiles/stone.png'},
    )
    items['path'] = (
        _fill_pattern((152, 114, 76), (178, 138, 96), (124, 90, 58)),
        {'category': 'tile', 'solid': False, 'file': 'tiles/path.png'},
    )
    wall = _blank_surface()
    wall.fill((74, 84, 104))
    for y in (0, 7, 15):
        pg.draw.line(wall, (44, 52, 68), (0, y), (15, y))
    for x in (0, 8):
        pg.draw.line(wall, (44, 52, 68), (x, 0), (x, 7))
        pg.draw.line(wall, (44, 52, 68), ((x + 4) % 16, 8), ((x + 4) % 16, 15))
    items['wall'] = (wall, {'category': 'tile', 'solid': True, 'file': 'tiles/wall.png'})

    water = _fill_pattern((38, 96, 172), (74, 152, 224), (28, 72, 136))
    items['water'] = (water, {'category': 'tile', 'solid': True, 'file': 'tiles/water.png'})

    stairs = _blank_surface()
    stairs.fill((48, 56, 72))
    for step in range(4):
        y0 = 2 + step * 3
        shade = 190 - step * 32
        pg.draw.rect(stairs, (shade, shade - 14, shade - 36), (2, y0, 12, 2))
    pg.draw.rect(stairs, (24, 28, 38), (1, 1, 14, 14), 1)
    items['stairs'] = (stairs, {'category': 'tile', 'solid': False, 'file': 'tiles/stairs.png'})

    hero = _blank_surface()
    pg.draw.rect(hero, (42, 168, 86), (3, 4, 10, 10))
    pg.draw.rect(hero, (236, 206, 158), (4, 2, 8, 5))
    pg.draw.rect(hero, (32, 134, 68), (4, 1, 8, 2))
    pg.draw.rect(hero, (30, 34, 44), (5, 4, 2, 2))
    pg.draw.rect(hero, (30, 34, 44), (9, 4, 2, 2))
    pg.draw.rect(hero, (236, 194, 72), (1, 6, 3, 6))
    items['hero'] = (hero, {'category': 'sprite', 'solid': False, 'file': 'sprites/hero.png'})

    return items


def _make_blank_room_grid(base_tile: str = 'stone', with_border: bool = True) -> list[list[str]]:
    grid = [[base_tile for _ in range(ROOM_COLS)] for _ in range(ROOM_ROWS)]
    if with_border:
        for x in range(ROOM_COLS):
            grid[0][x] = 'wall'
            grid[ROOM_ROWS - 1][x] = 'wall'
        for y in range(ROOM_ROWS):
            grid[y][0] = 'wall'
            grid[y][ROOM_COLS - 1] = 'wall'
    return grid


def _make_starter_world(world_num: int) -> dict:
    town_grid = _make_blank_room_grid('stone', with_border=True)
    for y in range(4, 7):
        town_grid[y][ROOM_COLS - 1] = 'path'
    for x in range(4, 20):
        town_grid[5][x] = 'path'

    wilds_grid = _make_blank_room_grid('grass', with_border=True)
    for y in range(4, 7):
        wilds_grid[y][0] = 'path'
    for x in range(0, 14):
        wilds_grid[5][x] = 'path'

    return {
        'version': 2,
        'world': world_num,
        'cols': ROOM_COLS,
        'rows': ROOM_ROWS,
        'tile_size': TILE_SIZE,
        'start_map': 'overworld',
        'maps': {
            'overworld': {
                'title': 'Overworld',
                'start_room': 'town',
                'blocked_links': [],
                'rooms': {
                    'town': {
                        'title': 'Greentown Square' if world_num == 1 else f'World {world_num} Plaza',
                        'grid_pos': [0, 0],
                        'tiles': town_grid,
                        'triggers': [
                            {'key': 'story', 'x': 11, 'y': 1},
                            {'key': 'hospital', 'x': 4, 'y': 3},
                            {'key': 'market', 'x': 4, 'y': 7},
                            {'key': 'map', 'x': 16, 'y': 5},
                            {'key': 'save', 'x': 11, 'y': 9},
                            {'key': 'quit', 'x': 19, 'y': 9},
                        ],
                        'warps': [],
                    },
                    'wilds': {
                        'title': 'Outskirts & Training Grounds',
                        'grid_pos': [1, 0],
                        'tiles': wilds_grid,
                        'triggers': [
                            {'key': 'battle', 'x': 12, 'y': 5},
                            {'key': 'gym', 'x': 19, 'y': 2},
                            {'key': 'alchemy', 'x': 19, 'y': 8},
                            {'key': 'story', 'x': 5, 'y': 2},
                        ],
                        'warps': [],
                    },
                },
            },
        },
    }


def _normalize_world_data(data: dict, world_num: int) -> dict:
    """Ensure v1 world JSONs cleanly upgrade in-memory to v2 multi-map format."""
    if 'maps' not in data:
        rooms = data.get('rooms', {})
        for rm in rooms.values():
            rm.setdefault('warps', [])
        return {
            'version': 2,
            'world': world_num,
            'cols': data.get('cols', ROOM_COLS),
            'rows': data.get('rows', ROOM_ROWS),
            'tile_size': data.get('tile_size', TILE_SIZE),
            'start_map': 'overworld',
            'maps': {
                'overworld': {
                    'title': 'Overworld',
                    'start_room': data.get('start_room', next(iter(rooms), 'town')),
                    'blocked_links': data.get('blocked_links', []),
                    'rooms': rooms,
                },
            },
        }
    for mdata in data['maps'].values():
        mdata.setdefault('blocked_links', [])
        mdata.setdefault('link_conds', {})
        for rm in mdata.get('rooms', {}).values():
            rm.setdefault('warps', [])
            rm.setdefault('triggers', [])
            rm.setdefault('layers', [])
            rm.setdefault('tile_conds', {})
            rm.setdefault('story_events', [])
            rm.setdefault('story_ch', None)
            rm.setdefault('story_wave', None)
    data.setdefault('start_map', next(iter(data['maps']), 'overworld'))
    data['version'] = 2
    return data


class Button:
    def __init__(self, rect, text: str, bg=BG_CARD, hover=(62, 76, 106),
                 fg=TEXT_MAIN, active=False, font=None):
        self.rect = pg.Rect(rect)
        self.text = text
        self.bg = bg
        self.hover = hover
        self.fg = fg
        self.active = active
        self.font = font

    def draw(self, screen: pg.Surface, fallback_font: pg.font.Font, mouse_pos: tuple[int, int]) -> None:
        f = self.font or fallback_font
        hovered = self.rect.collidepoint(mouse_pos)
        fill = (58, 104, 164) if self.active else (self.hover if hovered else self.bg)
        border = TEXT_GOLD if self.active else BORDER
        pg.draw.rect(screen, fill, self.rect, border_radius=6)
        pg.draw.rect(screen, border, self.rect, width=(2 if self.active else 1), border_radius=6)
        lbl = f.render(self.text, True, self.fg)
        screen.blit(lbl, lbl.get_rect(center=self.rect.center))

    def clicked(self, event: pg.event.Event) -> bool:
        return (
            event.type == pg.MOUSEBUTTONDOWN
            and event.button == 1
            and self.rect.collidepoint(event.pos)
        )


class MapEditor:
    """All-in-one Micro (Tile/Sprite), Macro (Room), and Super-Macro (Overworld + Warps) studio."""

    def __init__(self, headless: bool = False):
        ensure_asset_dirs()
        if not pg.get_init():
            pg.init()
        if not pg.font.get_init():
            pg.font.init()

        self.headless = headless
        if not headless:
            self.screen = pg.display.set_mode((WIN_W, WIN_H), pg.RESIZABLE)
            pg.display.set_caption("Mainenkedren Tile & Overworld Studio")
        else:
            self.screen = pg.Surface((WIN_W, WIN_H))

        self.clock = pg.time.Clock()
        self.font_title = pg.font.SysFont('segoeui', 16, bold=True) or pg.font.Font(None, 22)
        self.font_reg = pg.font.SysFont('segoeui', 13) or pg.font.Font(None, 18)
        self.font_small = pg.font.SysFont('segoeui', 11, bold=True) or pg.font.Font(None, 15)

        self.tab = 0  # 0=Micro, 1=Macro, 2=Super-Macro
        self.world_num = 1
        self.map_id = 'overworld'
        self.status_msg = "Ready"
        self.status_until = 0.0

        # Asset state
        self.tileset: dict[str, dict] = {}
        self.surfaces: dict[str, pg.Surface] = {}
        self.palette: list[tuple[int, int, int]] = [tuple(c) for c in DEFAULT_PALETTE]
        self.palette_idx = 4
        self.rgb_focus: int | None = None
        self.rgb_input = ''
        self.dragging_slider: int | None = None

        # Micro mode state
        self.micro_tool = 'pencil'
        self.show_grid = True
        self.mirror_h = False
        self.selected_asset = 'grass'
        self.micro_scroll = 0
        self.asset_rename_active = False
        self.asset_rename_buf = ''

        # Macro mode state
        self.worlds: dict[int, dict] = {}
        self.current_room_id = 'town'
        self.macro_layer = 'tile'  # tile, trigger, warp, story
        self.macro_tile_id = 'grass'
        self.macro_trigger_idx = 0
        self.macro_warp_style_idx = 0
        self.macro_z = 0
        self.macro_scroll = 0
        self.tile_cond_mode = False
        self.trig_cond_op = 'always'  # always, eq_p, min_p, max_p, range
        self.cond_op = 'eq_p'         # eq_p, min_p, max_p, range
        self.cond_p = 0
        self.custom_cond: dict | None = None
        self.cond_range_active = False
        self.cond_range_buf = ''
        self.cond_range_target: str | tuple | None = None
        self.story_kind = 'enemy'     # spawn, enemy, ambush
        self.story_ch = 0
        self.story_wave = 1
        self.enemy_names = _load_enemy_names()
        self.enemy_idx = 0
        self.link_gate_mode = False
        self.link_gate_p = 1
        self.room_rename_active = False
        self.room_rename_buf = ''
        self._last_tile_click: tuple[str, float] = ('', 0.0)

        # Super-Macro infinite grid + Warp Linker state
        self.selected_room_for_place: str | None = None
        self.selected_rooms: set[str] = set()
        self.batch_ch = 0
        self.batch_wave = 1
        self.selected_warp_id: str | None = None
        self.super_room_scroll = 0
        self.super_warp_scroll = 0
        self._super_room_list_rect = pg.Rect(0, 0, 0, 0)
        self._super_warp_list_rect = pg.Rect(0, 0, 0, 0)
        self._micro_vis = 1
        self._macro_vis = 1
        self._super_room_vis = 1
        self._super_warp_vis = 1
        self.linking_source: tuple[int, str, str, str] | None = None  # (w, map, room, warp_id)
        self.tile_pick_target: tuple[int, str, str] | None = None  # (w, map, room)
        self.two_way_link = True
        self.sort_mode = 'default'
        self.sort_dropdown_open = False
        self._sort_btn_rect = pg.Rect(0, 0, 0, 0)
        self._sort_option_rects: list[tuple[pg.Rect, str]] = []
        self.context_menu: dict | None = None
        self._block_paint_until_release = False
        self._rename_target_room: str | None = None
        self.cam_x = -2.2
        self.cam_y = -1.5
        self.grid_zoom = 1.0
        self._panning = False
        self._pan_start: tuple[int, int, float, float] | None = None
        self.map_rename_active = False
        self.map_rename_buf = ''
        self._last_grid_click: tuple[str, float] = ('', 0.0)

        self.load_all()
        self._sync_room_story_defaults()
        self.center_camera()

    def set_status(self, msg: str, duration: float = 3.0) -> None:
        self.status_msg = msg
        self.status_until = pg.time.get_ticks() / 1000.0 + duration

    def load_all(self) -> None:
        """Load tileset.json, PNGs, and world maps, generating starters if absent."""
        if not os.path.exists(TILESET_PATH):
            starters = _make_starter_surfaces()
            for tid, (surf, meta) in starters.items():
                self.surfaces[tid] = surf
                self.tileset[tid] = meta
            self.save_tileset()
        else:
            with open(TILESET_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.tileset = data.get('assets', {})
            saved_pal = data.get('palette')
            if isinstance(saved_pal, list) and len(saved_pal) == 20:
                self.palette = [tuple(c[:3]) for c in saved_pal]
            for tid, meta in self.tileset.items():
                full_path = os.path.join(ASSETS_DIR, meta['file'])
                if os.path.exists(full_path):
                    self.surfaces[tid] = pg.image.load(full_path)
                    if not self.headless:
                        self.surfaces[tid] = self.surfaces[tid].convert_alpha()
                else:
                    self.surfaces[tid] = _blank_surface()

        if self.selected_asset not in self.tileset and self.tileset:
            self.selected_asset = next(iter(self.tileset))

        for wn in (1, 2):
            mpath = os.path.join(MAPS_DIR, f'world_{wn}.json')
            if os.path.exists(mpath):
                with open(mpath, 'r', encoding='utf-8') as f:
                    self.worlds[wn] = _normalize_world_data(json.load(f), wn)
            else:
                self.worlds[wn] = _make_starter_world(wn)
                self.save_world(wn)

        wdata = self.worlds[self.world_num]
        if self.map_id not in wdata['maps']:
            self.map_id = wdata.get('start_map', next(iter(wdata['maps'])))
        mdata = wdata['maps'][self.map_id]
        if self.current_room_id not in mdata['rooms'] and mdata['rooms']:
            self.current_room_id = next(iter(mdata['rooms']))

    def save_tileset(self) -> None:
        ensure_asset_dirs()
        for tid, meta in self.tileset.items():
            surf = self.surfaces.get(tid, _blank_surface())
            out_path = os.path.join(ASSETS_DIR, meta['file'])
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            pg.image.save(surf, out_path)
        payload = {
            'tile_size': TILE_SIZE,
            'palette': [list(c) for c in self.palette],
            'assets': self.tileset,
        }
        with open(TILESET_PATH, 'w', encoding='utf-8') as f:
            json.dump(payload, f, indent=2)

    def save_world(self, world_num: int) -> None:
        ensure_asset_dirs()
        mpath = os.path.join(MAPS_DIR, f'world_{world_num}.json')
        with open(mpath, 'w', encoding='utf-8') as f:
            json.dump(self.worlds[world_num], f, indent=2)

    def save_all(self) -> None:
        self.save_tileset()
        for wn in self.worlds:
            self.save_world(wn)
        self.set_status("Saved tiles, sprites & maps to game/assets/")

    def _current_world(self) -> dict:
        return self.worlds[self.world_num]

    def _current_map(self) -> dict:
        w = self._current_world()
        if self.map_id not in w['maps']:
            self.map_id = next(iter(w['maps']))
        return w['maps'][self.map_id]

    def _current_room(self) -> dict:
        m = self._current_map()
        if self.current_room_id not in m['rooms']:
            self.current_room_id = next(iter(m['rooms']))
        return m['rooms'][self.current_room_id]

    def _tile_ids(self) -> list[str]:
        return [k for k, m in self.tileset.items() if m.get('category', 'tile') == 'tile']

    def _next_unique_name(self, base: str, existing) -> str:
        if base not in existing:
            return base
        n = 2
        while f"{base}_{n}" in existing:
            n += 1
        return f"{base}_{n}"

    def _create_asset(self, category: str) -> None:
        name = self._next_unique_name(category, self.tileset)
        folder = 'sprites' if category == 'sprite' else 'tiles'
        self.tileset[name] = {
            'category': category,
            'solid': False,
            'file': f'{folder}/{name}.png',
        }
        self.surfaces[name] = _blank_surface()
        self.selected_asset = name
        self.set_status(f"Created new {category}: {name}")

    def _duplicate_asset(self, tid: str) -> None:
        if tid not in self.tileset:
            return
        meta = dict(self.tileset[tid])
        cat = meta.get('category', 'tile')
        name = self._next_unique_name(f"{tid}_copy", self.tileset)
        folder = 'sprites' if cat == 'sprite' else 'tiles'
        meta['file'] = f"{folder}/{name}.png"
        self.tileset[name] = meta
        self.surfaces[name] = self.surfaces[tid].copy()
        self.selected_asset = name
        if cat == 'tile':
            self.macro_tile_id = name
        self.set_status(f"Duplicated '{tid}' -> '{name}'")

    def _flip_asset_h(self, tid: str) -> None:
        if tid in self.surfaces:
            self.surfaces[tid] = pg.transform.flip(self.surfaces[tid], True, False)
            self.set_status(f"Flipped '{tid}' horizontally")

    def _delete_selected_asset(self) -> None:
        if len(self.tileset) <= 1:
            self.set_status("Cannot delete the last asset.")
            return
        tid = self.selected_asset
        meta = self.tileset.pop(tid, None)
        self.surfaces.pop(tid, None)
        if meta:
            fpath = os.path.join(ASSETS_DIR, meta['file'])
            if os.path.exists(fpath):
                os.remove(fpath)
        fallback = next(iter(self.tileset))
        self.selected_asset = fallback
        if self.macro_tile_id == tid:
            tlist = self._tile_ids()
            self.macro_tile_id = tlist[0] if tlist else fallback
        for w in self.worlds.values():
            for mdata in w['maps'].values():
                for rm in mdata['rooms'].values():
                    for y in range(ROOM_ROWS):
                        for x in range(ROOM_COLS):
                            if rm['tiles'][y][x] == tid:
                                rm['tiles'][y][x] = self.macro_tile_id
                    for layer in rm.get('layers', []):
                        for y in range(ROOM_ROWS):
                            for x in range(ROOM_COLS):
                                if layer[y][x] == tid:
                                    layer[y][x] = None
        self.set_status(f"Deleted '{tid}'")

    def _flood_fill(self, surf: pg.Surface, sx: int, sy: int, target_rgba: tuple[int, int, int, int]) -> None:
        orig = tuple(surf.get_at((sx, sy)))
        if orig == target_rgba:
            return
        stack = [(sx, sy)]
        visited = set()
        while stack:
            x, y = stack.pop()
            if (x, y) in visited or not (0 <= x < TILE_SIZE and 0 <= y < TILE_SIZE):
                continue
            visited.add((x, y))
            if tuple(surf.get_at((x, y))) != orig:
                continue
            surf.set_at((x, y), target_rgba)
            stack.extend([(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)])

    @staticmethod
    def _room_tile_stack(room: dict, x: int, y: int) -> list[str]:
        stack = [room['tiles'][y][x]]
        for layer in room.get('layers', []):
            if 0 <= y < len(layer) and 0 <= x < len(layer[y]) and layer[y][x]:
                stack.append(layer[y][x])
        return stack

    def _render_room_thumbnail(self, room: dict, size: tuple[int, int]) -> pg.Surface:
        vsurf = pg.Surface((ROOM_COLS * TILE_SIZE, ROOM_ROWS * TILE_SIZE))
        for y in range(ROOM_ROWS):
            for x in range(ROOM_COLS):
                for tid in self._room_tile_stack(room, x, y):
                    tsurf = self.surfaces.get(tid)
                    if tsurf:
                        vsurf.blit(tsurf, (x * TILE_SIZE, y * TILE_SIZE))
        tr_colors = {k: col for k, _, col in TRIGGER_TYPES}
        for trig in room.get('triggers', []):
            col = tr_colors.get(trig['key'], TEXT_GOLD)
            pg.draw.rect(vsurf, col, (trig['x'] * TILE_SIZE + 2, trig['y'] * TILE_SIZE + 2, TILE_SIZE - 4, TILE_SIZE - 4))
        for wp in room.get('warps', []):
            col = TEXT_PURPLE if wp.get('target') else TEXT_RED
            pg.draw.rect(vsurf, col, (wp['x'] * TILE_SIZE + 3, wp['y'] * TILE_SIZE + 3, TILE_SIZE - 6, TILE_SIZE - 6))
        for ev in room.get('story_events', []):
            ek = ev.get('kind')
            col = TEXT_GREEN if ek == 'spawn' else (TEXT_GOLD if ek == 'ambush' else TEXT_RED)
            pg.draw.circle(vsurf, col, (ev['x'] * TILE_SIZE + TILE_SIZE // 2, ev['y'] * TILE_SIZE + TILE_SIZE // 2), 4)
        return pg.transform.scale(vsurf, size)

    @staticmethod
    def _draw_scrollbar(screen: pg.Surface, area: pg.Rect, offset: int,
                        visible: int, total: int) -> None:
        """Draw a subtle vertical scrollbar on the right edge when list overflows."""
        if total <= visible or area.height < 20:
            return
        track = pg.Rect(area.right - 6, area.y + 2, 4, area.height - 4)
        pg.draw.rect(screen, BG_DARK, track, border_radius=2)
        thumb_h = max(16, int(track.height * (visible / total)))
        max_off = max(1, total - visible)
        thumb_y = track.y + int((track.height - thumb_h) * (offset / max_off))
        pg.draw.rect(screen, TEXT_CYAN, (track.x, thumb_y, track.width, thumb_h), border_radius=2)

    # ------------------------------------------------------------------
    # TAB 0: MICRO MODE (16x16 PIXEL EDITOR + 20-SWATCH RGB PALETTE)
    # ------------------------------------------------------------------
    def _micro_layout(self, w: int, h: int) -> dict:
        swatch_y = 56
        swatch_size = 28
        swatch_gap = 4
        swatches = [
            pg.Rect(16 + i * (swatch_size + swatch_gap), swatch_y, swatch_size, swatch_size)
            for i in range(20)
        ]
        rgb_x = 16 + 20 * (swatch_size + swatch_gap) + 14
        rgb_boxes = [pg.Rect(rgb_x + i * 56, swatch_y, 50, 28) for i in range(3)]
        sliders = [pg.Rect(rgb_x + 178, swatch_y - 2 + i * 11, 130, 8) for i in range(3)]

        sidebar = pg.Rect(16, 102, 230, h - 120)
        right_panel = pg.Rect(w - 256, 102, 240, h - 120)
        avail_w = right_panel.x - sidebar.right - 32
        avail_h = h - 140
        pix_sz = max(12, min(avail_w // TILE_SIZE, avail_h // TILE_SIZE, 30))
        canvas = pg.Rect(
            sidebar.right + (avail_w - pix_sz * TILE_SIZE) // 2 + 16,
            116 + (avail_h - pix_sz * TILE_SIZE) // 2,
            pix_sz * TILE_SIZE,
            pix_sz * TILE_SIZE,
        )
        return {
            'swatches': swatches,
            'rgb_boxes': rgb_boxes,
            'sliders': sliders,
            'sidebar': sidebar,
            'right': right_panel,
            'canvas': canvas,
            'pix_sz': pix_sz,
        }

    def _draw_micro(self, screen: pg.Surface, w: int, h: int, mouse_pos: tuple[int, int]) -> list[tuple[Button, callable]]:
        lo = self._micro_layout(w, h)
        actions: list[tuple[Button, callable]] = []

        pg.draw.rect(screen, BG_PANEL, (10, 48, w - 20, 44), border_radius=6)
        for i, sr in enumerate(lo['swatches']):
            pg.draw.rect(screen, self.palette[i], sr, border_radius=4)
            bcol = TEXT_GOLD if i == self.palette_idx else BORDER
            pg.draw.rect(screen, bcol, sr, width=(2 if i == self.palette_idx else 1), border_radius=4)

        cur_rgb = self.palette[self.palette_idx]
        lbls = ('R', 'G', 'B')
        slider_cols = ((220, 70, 70), (70, 200, 90), (70, 140, 235))
        for i, br in enumerate(lo['rgb_boxes']):
            focused = (self.rgb_focus == i)
            pg.draw.rect(screen, BG_DARK, br, border_radius=4)
            pg.draw.rect(screen, TEXT_GOLD if focused else BORDER, br, width=(2 if focused else 1), border_radius=4)
            val_txt = self.rgb_input if focused else f"{lbls[i]}:{cur_rgb[i]}"
            t = self.font_small.render(val_txt, True, TEXT_MAIN)
            screen.blit(t, t.get_rect(center=br.center))

        for i, sl in enumerate(lo['sliders']):
            pg.draw.rect(screen, BG_DARK, sl, border_radius=3)
            fill_w = int(sl.width * (cur_rgb[i] / 255.0))
            if fill_w > 0:
                pg.draw.rect(screen, slider_cols[i], (sl.x, sl.y, fill_w, sl.height), border_radius=3)
            pg.draw.circle(screen, TEXT_MAIN, (sl.x + fill_w, sl.centery), 5)

        sb = lo['sidebar']
        pg.draw.rect(screen, BG_PANEL, sb, border_radius=8)
        pg.draw.rect(screen, BORDER, sb, width=1, border_radius=8)
        screen.blit(self.font_title.render("Tiles & Sprites", True, TEXT_MAIN), (sb.x + 12, sb.y + 10))

        b_new_t = Button((sb.x + 10, sb.y + 38, 100, 28), "+ Tile")
        b_new_s = Button((sb.x + 118, sb.y + 38, 102, 28), "+ Sprite")
        actions.append((b_new_t, lambda: self._create_asset('tile')))
        actions.append((b_new_s, lambda: self._create_asset('sprite')))

        list_y = sb.y + 76
        list_bottom = sb.bottom - 44
        row_step = 32
        self._micro_vis = max(1, (list_bottom - list_y) // row_step)
        asset_items = list(self.tileset.items())
        self.micro_scroll = max(0, min(max(0, len(asset_items) - self._micro_vis), self.micro_scroll))
        self._micro_asset_rects = []
        for idx, (tid, meta) in enumerate(asset_items[self.micro_scroll:self.micro_scroll + self._micro_vis]):
            rr = pg.Rect(sb.x + 10, list_y + idx * row_step, sb.width - 26, 28)
            sel = (tid == self.selected_asset)
            pg.draw.rect(screen, (52, 74, 112) if sel else BG_CARD, rr, border_radius=5)
            pg.draw.rect(screen, TEXT_GOLD if sel else BORDER, rr, width=1, border_radius=5)
            screen.blit(pg.transform.scale(self.surfaces[tid], (20, 20)), (rr.x + 6, rr.y + 4))
            tag = 'S' if meta.get('category') == 'sprite' else ('#' if meta.get('solid') else ' ')
            txt = self.font_reg.render(f"{tid} [{tag.strip()}]" if tag.strip() else tid, True, TEXT_MAIN)
            screen.blit(txt, (rr.x + 32, rr.y + 5))
            self._micro_asset_rects.append((rr, tid))
        self._draw_scrollbar(screen, pg.Rect(sb.x + 4, list_y, sb.width - 8, list_bottom - list_y),
                             self.micro_scroll, self._micro_vis, len(asset_items))

        b_del = Button((sb.x + 10, sb.bottom - 38, sb.width - 20, 28), "Delete Selected", bg=(110, 44, 52), hover=(150, 58, 66))
        actions.append((b_del, self._delete_selected_asset))

        cv = lo['canvas']
        psz = lo['pix_sz']
        surf = self.surfaces[self.selected_asset]
        for py in range(TILE_SIZE):
            for px in range(TILE_SIZE):
                pr = pg.Rect(cv.x + px * psz, cv.y + py * psz, psz, psz)
                chk = (34, 40, 52) if (px + py) % 2 == 0 else (44, 52, 66)
                pg.draw.rect(screen, chk, pr)
                c = surf.get_at((px, py))
                if c.a > 0:
                    s_pix = pg.Surface((psz, psz), pg.SRCALPHA)
                    s_pix.fill(c)
                    screen.blit(s_pix, pr.topleft)
                if self.show_grid:
                    pg.draw.rect(screen, (26, 30, 40), pr, width=1)
        pg.draw.rect(screen, TEXT_CYAN, cv, width=2)

        rp = lo['right']
        pg.draw.rect(screen, BG_PANEL, rp, border_radius=8)
        pg.draw.rect(screen, BORDER, rp, width=1, border_radius=8)
        screen.blit(self.font_title.render("Tools & Properties", True, TEXT_MAIN), (rp.x + 12, rp.y + 10))

        tools = [('pencil', 'Pencil (B)'), ('bucket', 'Bucket (G)'), ('eraser', 'Eraser (E)'), ('eyedropper', 'Dropper (I)')]
        for i, (tk, tlbl) in enumerate(tools):
            bx = rp.x + 12 + (i % 2) * 110
            by = rp.y + 40 + (i // 2) * 34
            bt = Button((bx, by, 104, 28), tlbl, active=(self.micro_tool == tk))
            actions.append((bt, lambda k=tk: setattr(self, 'micro_tool', k)))

        meta = self.tileset[self.selected_asset]
        b_grid = Button((rp.x + 12, rp.y + 114, 104, 28), "Grid", active=self.show_grid)
        b_mir = Button((rp.x + 122, rp.y + 114, 104, 28), "Mirror H", active=self.mirror_h)
        actions.append((b_grid, lambda: setattr(self, 'show_grid', not self.show_grid)))
        actions.append((b_mir, lambda: setattr(self, 'mirror_h', not self.mirror_h)))

        b_solid = Button((rp.x + 12, rp.y + 150, 214, 28),
                         f"Solid (Blocks Walk): {'YES' if meta.get('solid') else 'NO'}",
                         active=bool(meta.get('solid')))
        actions.append((b_solid, lambda m=meta: m.update(solid=not m.get('solid', False))))

        b_cat = Button((rp.x + 12, rp.y + 184, 214, 28), f"Type: {meta.get('category', 'tile').upper()}")
        actions.append((b_cat, self._toggle_asset_category))

        b_ren = Button((rp.x + 12, rp.y + 218, 214, 28),
                       self.asset_rename_buf + "_" if self.asset_rename_active else f"Rename: {self.selected_asset}",
                       active=self.asset_rename_active)
        actions.append((b_ren, self._start_asset_rename))

        b_clr = Button((rp.x + 12, rp.y + 252, 214, 28), "Clear Tile", bg=(105, 48, 56))
        actions.append((b_clr, lambda: self.surfaces[self.selected_asset].fill((0, 0, 0, 0))))

        screen.blit(self.font_small.render("3x3 Tile Preview (2x):", True, TEXT_MUTED), (rp.x + 14, rp.y + 296))
        pv_x, pv_y = rp.x + 14, rp.y + 318
        scaled2 = pg.transform.scale(surf, (32, 32))
        for ry in range(3):
            for rx in range(3):
                pg.draw.rect(screen, BG_DARK, (pv_x + rx * 32, pv_y + ry * 32, 32, 32))
                screen.blit(scaled2, (pv_x + rx * 32, pv_y + ry * 32))
        pg.draw.rect(screen, BORDER, (pv_x, pv_y, 96, 96), width=1)

        screen.blit(self.font_small.render("1x:", True, TEXT_MUTED), (pv_x + 116, pv_y))
        pg.draw.rect(screen, BG_DARK, (pv_x + 116, pv_y + 18, 16, 16))
        screen.blit(surf, (pv_x + 116, pv_y + 18))

        for btn, _ in actions:
            btn.draw(screen, self.font_small, mouse_pos)
        return actions

    def _toggle_asset_category(self) -> None:
        tid = self.selected_asset
        meta = self.tileset[tid]
        new_cat = 'sprite' if meta.get('category', 'tile') == 'tile' else 'tile'
        old_path = os.path.join(ASSETS_DIR, meta['file'])
        folder = 'sprites' if new_cat == 'sprite' else 'tiles'
        meta['category'] = new_cat
        meta['file'] = f"{folder}/{tid}.png"
        if os.path.exists(old_path):
            pg.image.save(self.surfaces[tid], os.path.join(ASSETS_DIR, meta['file']))
            if os.path.normpath(old_path) != os.path.normpath(os.path.join(ASSETS_DIR, meta['file'])):
                os.remove(old_path)

    def _start_asset_rename(self) -> None:
        self.asset_rename_active = True
        self.asset_rename_buf = self.selected_asset

    def _commit_asset_rename(self) -> None:
        new_name = self.asset_rename_buf.strip().replace(' ', '_')
        self.asset_rename_active = False
        old_name = self.selected_asset
        if not new_name or new_name == old_name or new_name in self.tileset:
            return
        meta = self.tileset.pop(old_name)
        surf = self.surfaces.pop(old_name)
        old_path = os.path.join(ASSETS_DIR, meta['file'])
        folder = 'sprites' if meta.get('category') == 'sprite' else 'tiles'
        meta['file'] = f"{folder}/{new_name}.png"
        self.tileset[new_name] = meta
        self.surfaces[new_name] = surf
        self.selected_asset = new_name
        if self.macro_tile_id == old_name:
            self.macro_tile_id = new_name
        if os.path.exists(old_path):
            os.remove(old_path)
        for w in self.worlds.values():
            for mdata in w['maps'].values():
                for rm in mdata['rooms'].values():
                    for y in range(ROOM_ROWS):
                        for x in range(ROOM_COLS):
                            if rm['tiles'][y][x] == old_name:
                                rm['tiles'][y][x] = new_name
                    for layer in rm.get('layers', []):
                        for y in range(ROOM_ROWS):
                            for x in range(ROOM_COLS):
                                if layer[y][x] == old_name:
                                    layer[y][x] = new_name
        self.set_status(f"Renamed '{old_name}' -> '{new_name}'")

    # ------------------------------------------------------------------
    # TAB 1: MACRO MODE (24x11 ROOM BUILDER + EDIT TILE IN MICRO + WARPS)
    # ------------------------------------------------------------------
    def _macro_layout(self, w: int, h: int) -> dict:
        sb = pg.Rect(16, 54, 248, h - 72)
        avail_w = w - sb.right - 36
        avail_h = h - 130
        tsize = max(18, min(avail_w // ROOM_COLS, avail_h // ROOM_ROWS, 36))
        canvas = pg.Rect(
            sb.right + (avail_w - tsize * ROOM_COLS) // 2 + 16,
            106 + (avail_h - tsize * ROOM_ROWS) // 2,
            tsize * ROOM_COLS,
            tsize * ROOM_ROWS,
        )
        return {'sb': sb, 'canvas': canvas, 'tsize': tsize}

    def _edit_macro_tile_in_micro(self) -> None:
        if self.macro_tile_id in self.tileset:
            self.selected_asset = self.macro_tile_id
            self.tab = 0

    def _draw_macro(self, screen: pg.Surface, w: int, h: int, mouse_pos: tuple[int, int]) -> list[tuple[Button, callable]]:
        lo = self._macro_layout(w, h)
        actions: list[tuple[Button, callable]] = []
        mdata = self._current_map()
        room = self._current_room()
        room_ids = list(mdata['rooms'].keys())

        bar = pg.Rect(lo['sb'].right + 16, 54, w - lo['sb'].right - 32, 42)
        pg.draw.rect(screen, BG_PANEL, bar, border_radius=6)
        b_prev = Button((bar.x + 8, bar.y + 7, 28, 28), "<")
        b_next = Button((bar.x + 40, bar.y + 7, 28, 28), ">")
        actions.append((b_prev, lambda: self._cycle_room(-1)))
        actions.append((b_next, lambda: self._cycle_room(+1)))

        room = self._current_room()
        rc = room.get('story_ch')
        rw = room.get('story_wave')
        tag_s = f" [Ch{rc}" + (f" W{rw}]" if rw is not None else "]") if rc is not None else ""
        r_lbl = self.font_title.render(f"{self.map_id} / {self.current_room_id}{tag_s} ({len(room_ids)})", True, TEXT_GOLD)
        screen.blit(r_lbl, (bar.x + 76, bar.y + 10))

        rx = bar.right - 538
        b_zm = Button((rx, bar.y + 7, 26, 28), "Z-")
        b_zp = Button((rx + 84, bar.y + 7, 26, 28), "Z+")
        z_lbl = self.font_small.render(f"Z:{self.macro_z}" + ("(B)" if self.macro_z == 0 else "(Ov)"), True, TEXT_CYAN)
        screen.blit(z_lbl, (rx + 30, bar.y + 13))
        b_ren = Button((rx + 120, bar.y + 7, 114, 28),
                       self.room_rename_buf + "_" if self.room_rename_active else "Rename Room",
                       active=self.room_rename_active)
        b_new = Button((rx + 240, bar.y + 7, 88, 28), "+ Room")
        b_fill = Button((rx + 334, bar.y + 7, 94, 28), "Fill Base" if self.macro_z == 0 else f"Clear Z{self.macro_z}")
        b_del = Button((rx + 434, bar.y + 7, 94, 28), "Del Room", bg=(110, 44, 52))
        actions.extend([
            (b_zm, lambda: setattr(self, 'macro_z', max(0, self.macro_z - 1))),
            (b_zp, lambda: setattr(self, 'macro_z', min(8, self.macro_z + 1))),
            (b_ren, self._start_room_rename),
            (b_new, self._create_room),
            (b_fill, self._fill_room_base),
            (b_del, self._delete_current_room),
        ])

        sb = lo['sb']
        pg.draw.rect(screen, BG_PANEL, sb, border_radius=8)
        pg.draw.rect(screen, BORDER, sb, width=1, border_radius=8)
        b_mt = Button((sb.x + 6, sb.y + 10, 56, 28), "Tiles", active=(self.macro_layer == 'tile'))
        b_mp = Button((sb.x + 66, sb.y + 10, 56, 28), "Trigs", active=(self.macro_layer == 'trigger'))
        b_mw = Button((sb.x + 126, sb.y + 10, 56, 28), "Warps", active=(self.macro_layer == 'warp'))
        b_ms = Button((sb.x + 186, sb.y + 10, 58, 28), "Story", active=(self.macro_layer == 'story'))
        actions.extend([
            (b_mt, lambda: setattr(self, 'macro_layer', 'tile')),
            (b_mp, lambda: setattr(self, 'macro_layer', 'trigger')),
            (b_mw, lambda: setattr(self, 'macro_layer', 'warp')),
            (b_ms, lambda: setattr(self, 'macro_layer', 'story')),
        ])

        self._macro_palette_rects = []
        list_y = sb.y + 48
        if self.macro_layer == 'tile':
            list_bottom = sb.bottom - 124
            row_step = 34
            tids = self._tile_ids()
            self._macro_vis = max(1, (list_bottom - list_y) // row_step)
            self.macro_scroll = max(0, min(max(0, len(tids) - self._macro_vis), self.macro_scroll))
            for idx, tid in enumerate(tids[self.macro_scroll:self.macro_scroll + self._macro_vis]):
                rr = pg.Rect(sb.x + 10, list_y + idx * row_step, sb.width - 26, 30)
                sel = (tid == self.macro_tile_id)
                pg.draw.rect(screen, (52, 74, 112) if sel else BG_CARD, rr, border_radius=5)
                pg.draw.rect(screen, TEXT_GOLD if sel else BORDER, rr, width=1, border_radius=5)
                screen.blit(pg.transform.scale(self.surfaces[tid], (22, 22)), (rr.x + 6, rr.y + 4))
                solid_tag = " [SOLID]" if self.tileset[tid].get('solid') else ""
                screen.blit(self.font_reg.render(f"{tid}{solid_tag}", True, TEXT_MAIN), (rr.x + 34, rr.y + 6))
                self._macro_palette_rects.append((rr, tid))
            self._draw_scrollbar(screen, pg.Rect(sb.x + 4, list_y, sb.width - 8, list_bottom - list_y),
                                 self.macro_scroll, self._macro_vis, len(tids))
            cy_bar = sb.bottom - 118
            ch_str = f"Ch{rc}" if rc is not None else f"P{self.cond_p}"
            screen.blit(self.font_small.render(f"Show if (True=Vis, Z{self.macro_z}, {ch_str}):", True, TEXT_MUTED), (sb.x + 10, cy_bar))
            b_tc = Button((sb.x + 10, cy_bar + 18, 78, 26),
                          "Show: ON" if self.tile_cond_mode else "Show: OFF",
                          active=self.tile_cond_mode)
            if self.cond_op == 'range':
                op_txt = self._format_cond_badge(self.custom_cond) or "Range"
            else:
                op_sym = '==' if self.cond_op == 'eq_p' else ('>=' if self.cond_op == 'min_p' else '<=')
                op_txt = f"P{op_sym}{self.cond_p}"
            b_op = Button((sb.x + 92, cy_bar + 18, 70, 26), op_txt)
            b_pm = Button((sb.x + 166, cy_bar + 18, 34, 26), "P-")
            b_pp = Button((sb.x + 204, cy_bar + 18, 34, 26), "P+")
            cur_rng_lbl = (
                f"Range: {self._format_cond_expr(self.custom_cond)}"
                if self.custom_cond else "Range (e.g. 2<=p<=13)"
            )
            b_rng = Button((sb.x + 10, cy_bar + 48, sb.width - 20, 24), cur_rng_lbl, active=(self.cond_op == 'range'))
            actions.extend([
                (b_tc, lambda: setattr(self, 'tile_cond_mode', not self.tile_cond_mode)),
                (b_op, lambda: setattr(self, 'cond_op', {'eq_p': 'min_p', 'min_p': 'max_p', 'max_p': 'range', 'range': 'eq_p'}[self.cond_op])),
                (b_pm, lambda: setattr(self, 'cond_p', max(0, self.cond_p - 1))),
                (b_pp, lambda: setattr(self, 'cond_p', min(32, self.cond_p + 1))),
                (b_rng, lambda: self._open_cond_range_prompt('tile', self.custom_cond)),
            ])
            b_edit_micro = Button((sb.x + 10, sb.bottom - 40, sb.width - 20, 30), "Edit Tile in Micro", bg=(46, 86, 136))
            actions.append((b_edit_micro, self._edit_macro_tile_in_micro))
        elif self.macro_layer == 'trigger':
            list_bottom = sb.bottom - 84
            row_step = 36
            self._macro_vis = max(1, (list_bottom - list_y) // row_step)
            self.macro_scroll = max(0, min(max(0, len(TRIGGER_TYPES) - self._macro_vis), self.macro_scroll))
            for local_i, (tkey, tlbl, tcol) in enumerate(TRIGGER_TYPES[self.macro_scroll:self.macro_scroll + self._macro_vis]):
                actual_i = self.macro_scroll + local_i
                rr = pg.Rect(sb.x + 10, list_y + local_i * row_step, sb.width - 26, 30)
                sel = (actual_i == self.macro_trigger_idx)
                pg.draw.rect(screen, (52, 74, 112) if sel else BG_CARD, rr, border_radius=5)
                pg.draw.rect(screen, TEXT_GOLD if sel else BORDER, rr, width=1, border_radius=5)
                pg.draw.rect(screen, tcol, (rr.x + 8, rr.y + 6, 18, 18), border_radius=3)
                screen.blit(self.font_reg.render(tlbl, True, TEXT_MAIN), (rr.x + 34, rr.y + 6))
                self._macro_palette_rects.append((rr, actual_i))
            self._draw_scrollbar(screen, pg.Rect(sb.x + 4, list_y, sb.width - 8, list_bottom - list_y),
                                 self.macro_scroll, self._macro_vis, len(TRIGGER_TYPES))
            screen.blit(self.font_small.render("Show if (True=Vis, False=Hid):", True, TEXT_MUTED), (sb.x + 10, sb.bottom - 78))
            if self.trig_cond_op == 'always':
                t_lbl = "Always"
            elif self.trig_cond_op == 'range':
                t_lbl = self._format_cond_badge(self.custom_cond) or "Range"
            else:
                t_sym = '==' if self.trig_cond_op == 'eq_p' else ('>=' if self.trig_cond_op == 'min_p' else '<=')
                t_lbl = f"P{t_sym}{self.cond_p}"
            b_trc = Button((sb.x + 10, sb.bottom - 60, 144, 24), f"Show: {t_lbl}", active=(self.trig_cond_op != 'always'))
            b_tpm = Button((sb.x + 158, sb.bottom - 60, 38, 24), "P-")
            b_tpp = Button((sb.x + 200, sb.bottom - 60, 38, 24), "P+")
            tr_rng_lbl = (
                f"Range: {self._format_cond_expr(self.custom_cond)}"
                if self.custom_cond else "Range (e.g. 2<=p<=13)"
            )
            b_tr_rng = Button((sb.x + 10, sb.bottom - 32, sb.width - 20, 24), tr_rng_lbl, active=(self.trig_cond_op == 'range'))
            actions.extend([
                (b_trc, lambda: setattr(self, 'trig_cond_op', {'always': 'eq_p', 'eq_p': 'min_p', 'min_p': 'max_p', 'max_p': 'range', 'range': 'always'}[self.trig_cond_op])),
                (b_tpm, lambda: setattr(self, 'cond_p', max(0, self.cond_p - 1))),
                (b_tpp, lambda: setattr(self, 'cond_p', min(32, self.cond_p + 1))),
                (b_tr_rng, lambda: self._open_cond_range_prompt('trig', self.custom_cond)),
            ])
        elif self.macro_layer == 'warp':
            for idx, (_, wlbl) in enumerate(WARP_STYLES):
                rr = pg.Rect(sb.x + 10, sb.y + 48 + idx * 36, sb.width - 20, 30)
                sel = (idx == self.macro_warp_style_idx)
                pg.draw.rect(screen, (52, 74, 112) if sel else BG_CARD, rr, border_radius=5)
                pg.draw.rect(screen, TEXT_GOLD if sel else BORDER, rr, width=1, border_radius=5)
                pg.draw.rect(screen, TEXT_PURPLE, (rr.x + 8, rr.y + 6, 18, 18), border_radius=4)
                screen.blit(self.font_reg.render(f"{wlbl} Warp", True, TEXT_MAIN), (rr.x + 34, rr.y + 6))
                self._macro_palette_rects.append((rr, idx))
            info = self.font_small.render("Link warps in Super-Macro!", True, TEXT_CYAN)
            screen.blit(info, (sb.x + 12, sb.y + 206))
        else:
            b_ks = Button((sb.x + 8, list_y, 74, 26), "Spawn", active=(self.story_kind == 'spawn'))
            b_ke = Button((sb.x + 86, list_y, 74, 26), "Enemy", active=(self.story_kind == 'enemy'))
            b_ka = Button((sb.x + 164, list_y, 76, 26), "Ambush", active=(self.story_kind == 'ambush'))
            b_cm = Button((sb.x + 8, list_y + 32, 30, 24), "-")
            b_cp = Button((sb.x + 86, list_y + 32, 30, 24), "+")
            b_wm = Button((sb.x + 128, list_y + 32, 30, 24), "-")
            b_wp = Button((sb.x + 208, list_y + 32, 30, 24), "+")
            actions.extend([
                (b_ks, lambda: setattr(self, 'story_kind', 'spawn')),
                (b_ke, lambda: setattr(self, 'story_kind', 'enemy')),
                (b_ka, lambda: setattr(self, 'story_kind', 'ambush')),
                (b_cm, lambda: setattr(self, 'story_ch', max(0, self.story_ch - 1))),
                (b_cp, lambda: setattr(self, 'story_ch', min(32, self.story_ch + 1))),
                (b_wm, lambda: setattr(self, 'story_wave', max(1, self.story_wave - 1))),
                (b_wp, lambda: setattr(self, 'story_wave', min(15, self.story_wave + 1))),
            ])
            screen.blit(self.font_small.render(f"Ch:{self.story_ch}", True, TEXT_GOLD), (sb.x + 42, list_y + 36))
            screen.blit(self.font_small.render(f"Wv:{self.story_wave}", True, TEXT_CYAN), (sb.x + 162, list_y + 36))
            if self.story_kind == 'enemy':
                elist_y = list_y + 64
                elist_bot = sb.bottom - 10
                row_step = 30
                self._macro_vis = max(1, (elist_bot - elist_y) // row_step)
                self.macro_scroll = max(0, min(max(0, len(self.enemy_names) - self._macro_vis), self.macro_scroll))
                for local_i, ename in enumerate(self.enemy_names[self.macro_scroll:self.macro_scroll + self._macro_vis]):
                    actual_i = self.macro_scroll + local_i
                    rr = pg.Rect(sb.x + 10, elist_y + local_i * row_step, sb.width - 26, 26)
                    sel = (actual_i == self.enemy_idx)
                    pg.draw.rect(screen, (52, 74, 112) if sel else BG_CARD, rr, border_radius=5)
                    pg.draw.rect(screen, TEXT_GOLD if sel else BORDER, rr, width=1, border_radius=5)
                    screen.blit(self.font_small.render(ename, True, TEXT_MAIN), (rr.x + 8, rr.y + 5))
                    self._macro_palette_rects.append((rr, actual_i))
                self._draw_scrollbar(screen, pg.Rect(sb.x + 4, elist_y, sb.width - 8, elist_bot - elist_y),
                                     self.macro_scroll, self._macro_vis, len(self.enemy_names))
            elif self.story_kind == 'spawn':
                screen.blit(self.font_small.render(f"Click tile to place Ch {self.story_ch} spawn.", True, TEXT_GREEN), (sb.x + 12, list_y + 72))
                screen.blit(self.font_small.render("Right-click removes event.", True, TEXT_MUTED), (sb.x + 12, list_y + 92))
            else:
                screen.blit(self.font_small.render(f"Place collective fight marker", True, TEXT_GOLD), (sb.x + 12, list_y + 72))
                screen.blit(self.font_small.render(f"for Ch {self.story_ch}, Wave {self.story_wave}.", True, TEXT_GOLD), (sb.x + 12, list_y + 90))
                screen.blit(self.font_small.render("Right-click removes event.", True, TEXT_MUTED), (sb.x + 12, list_y + 110))

        cv = lo['canvas']
        ts = lo['tsize']
        tile_conds = room.get('tile_conds', {})
        for y in range(ROOM_ROWS):
            for x in range(ROOM_COLS):
                tr = pg.Rect(cv.x + x * ts, cv.y + y * ts, ts, ts)
                pg.draw.rect(screen, BG_DARK, tr)
                for tid in self._room_tile_stack(room, x, y):
                    if tid in self.surfaces:
                        screen.blit(pg.transform.scale(self.surfaces[tid], (ts, ts)), tr.topleft)
                pg.draw.rect(screen, (28, 34, 46), tr, width=1)
                c_cur = tile_conds.get(f"{x},{y},{self.macro_z}")
                if c_cur:
                    pg.draw.rect(screen, TEXT_GOLD, tr, width=2)
                    c_lbl = self._format_cond_badge(c_cur)
                    cs = self.font_small.render(c_lbl, True, TEXT_GOLD)
                    screen.blit(cs, (tr.x + 2, tr.y + 1))

        tr_lookup = {k: (lbl, col) for k, lbl, col in TRIGGER_TYPES}
        for trig in room.get('triggers', []):
            tx, ty = trig['x'], trig['y']
            tr = pg.Rect(cv.x + tx * ts + 2, cv.y + ty * ts + 2, ts - 4, ts - 4)
            lbl, col = tr_lookup.get(trig['key'], (trig['key'], TEXT_GOLD))
            pg.draw.rect(screen, col, tr, border_radius=4)
            pg.draw.rect(screen, TEXT_MAIN, tr, width=1, border_radius=4)
            tag = self.font_small.render(lbl[:3].upper(), True, (12, 16, 22))
            screen.blit(tag, tag.get_rect(center=tr.center))
            tc_badge = self._format_cond_badge(trig if ('min_p' in trig or 'max_p' in trig) else None)
            if tc_badge:
                cs = self.font_small.render(tc_badge, True, TEXT_GOLD)
                screen.blit(cs, (tr.x - 1, tr.y - 10))

        for wp in room.get('warps', []):
            wx, wy = wp['x'], wp['y']
            wr = pg.Rect(cv.x + wx * ts + 2, cv.y + wy * ts + 2, ts - 4, ts - 4)
            linked = bool(wp.get('target'))
            pg.draw.rect(screen, TEXT_PURPLE if linked else TEXT_RED, wr, border_radius=5)
            pg.draw.rect(screen, TEXT_GOLD if linked else TEXT_MAIN, wr, width=2, border_radius=5)
            tag = self.font_small.render("W", True, (12, 16, 22))
            screen.blit(tag, tag.get_rect(center=wr.center))

        for ev in room.get('story_events', []):
            ex, ey = ev['x'], ev['y']
            er = pg.Rect(cv.x + ex * ts + 2, cv.y + ey * ts + 2, ts - 4, ts - 4)
            ek = ev.get('kind')
            if ek == 'spawn':
                pg.draw.rect(screen, TEXT_GREEN, er, width=2, border_radius=4)
                stxt = f"S{ev.get('ch', 0)}"
                scol = TEXT_GREEN
            elif ek == 'ambush':
                pts = [(er.centerx, er.y), (er.right, er.centery), (er.centerx, er.bottom), (er.x, er.centery)]
                pg.draw.polygon(screen, TEXT_RED, pts)
                pg.draw.polygon(screen, TEXT_GOLD, pts, width=2)
                stxt = f"A{ev.get('ch', 0)}"
                scol = TEXT_GOLD
            else:
                pg.draw.rect(screen, TEXT_RED, er, width=2, border_radius=4)
                stxt = f"M{ev.get('ch', 0)}"
                scol = TEXT_MAIN
            badge = self.font_small.render(stxt, True, scol)
            pg.draw.rect(screen, (12, 16, 24), (er.x, er.bottom - 14, badge.get_width() + 4, 14), border_radius=2)
            screen.blit(badge, (er.x + 2, er.bottom - 14))

        if cv.collidepoint(mouse_pos):
            gx = (mouse_pos[0] - cv.x) // ts
            gy = (mouse_pos[1] - cv.y) // ts
            pg.draw.rect(screen, TEXT_GOLD, (cv.x + gx * ts, cv.y + gy * ts, ts, ts), width=2)
        pg.draw.rect(screen, TEXT_CYAN, cv, width=2)

        for btn, _ in actions:
            btn.draw(screen, self.font_small, mouse_pos)
        return actions

    SORT_OPTIONS = [
        ('default', 'Default'),
        ('alpha_asc', 'A -> Z'),
        ('alpha_desc', 'Z -> A'),
        ('dist_00', 'Dist (0,0)'),
        ('start_first', 'Start First'),
        ('has_triggers', 'Has Triggers'),
        ('has_warps', 'Has Warps'),
        ('has_story', 'Has Story'),
    ]

    def _sorted_room_items(self, mdata: dict) -> list[tuple[str, dict]]:
        rooms = mdata.get('rooms', {})
        items = list(rooms.items())
        mode = self.sort_mode
        if mode == 'alpha_asc':
            return sorted(items, key=lambda kv: kv[0].lower())
        if mode == 'alpha_desc':
            return sorted(items, key=lambda kv: kv[0].lower(), reverse=True)
        if mode == 'dist_00':
            def _dk(kv):
                gp = kv[1].get('grid_pos')
                return (0, gp[0] ** 2 + gp[1] ** 2, kv[0].lower()) if gp else (1, 0, kv[0].lower())
            return sorted(items, key=_dk)
        if mode == 'start_first':
            sr = mdata.get('start_room')
            return sorted(items, key=lambda kv: (0 if kv[0] == sr else 1, kv[0].lower()))
        if mode == 'has_triggers':
            return sorted(items, key=lambda kv: (0 if kv[1].get('triggers') else 1, -len(kv[1].get('triggers', [])), kv[0].lower()))
        if mode == 'has_warps':
            return sorted(items, key=lambda kv: (0 if kv[1].get('warps') else 1, -len(kv[1].get('warps', [])), kv[0].lower()))
        if mode == 'has_story':
            return sorted(items, key=lambda kv: (0 if kv[1].get('story_events') else 1, -len(kv[1].get('story_events', [])), kv[0].lower()))
        return items

    def _sync_room_story_defaults(self) -> None:
        """Sync active chapter, wave, and conditional progress from the current room designation."""
        room = self._current_room()
        rc = room.get('story_ch')
        rw = room.get('story_wave')
        if rc is not None:
            self.story_ch = int(rc)
            self.cond_p = int(rc)
        if rw is not None:
            self.story_wave = max(1, int(rw))

    def _cond_dict_for(self, op: str, p: int) -> dict | None:
        if op == 'eq_p':
            return {'min_p': p, 'max_p': p}
        if op == 'min_p':
            return {'min_p': p}
        if op == 'max_p':
            return {'max_p': p}
        if op == 'range':
            return dict(self.custom_cond) if self.custom_cond else {'min_p': p, 'max_p': p}
        return None

    @staticmethod
    def _format_cond_badge(cond: dict | None) -> str:
        if not cond:
            return ''
        lo, hi = cond.get('min_p'), cond.get('max_p')
        if lo is not None and lo == hi:
            return f"={lo}"
        if lo is not None and hi is not None:
            return f"{lo}..{hi}"
        if lo is not None:
            return f">={lo}"
        if hi is not None:
            return f"<={hi}"
        return ''

    @staticmethod
    def _format_cond_expr(cond: dict | None) -> str:
        if not cond:
            return 'always'
        lo, hi = cond.get('min_p'), cond.get('max_p')
        if lo is not None and lo == hi:
            return f"P=={lo}"
        if lo is not None and hi is not None:
            return f"{lo}<=P<={hi}"
        if lo is not None:
            return f"P>={lo}"
        if hi is not None:
            return f"P<={hi}"
        return 'always'

    @staticmethod
    def _parse_cond_expr(expr: str) -> dict | None:
        """Parse Show-if progress expressions like '2<=p<=13', '2-13', 'p>=5', '3', or 'always'."""
        s = expr.strip().lower().replace(' ', '')
        if not s or s == 'always':
            return {}
        m = re.fullmatch(r'(\d+)(<=|<)p(<=|<)(\d+)', s)
        if m:
            lo = int(m.group(1)) + (1 if m.group(2) == '<' else 0)
            hi = int(m.group(4)) - (1 if m.group(3) == '<' else 0)
            return {'min_p': lo, 'max_p': hi} if lo <= hi else None
        m = re.fullmatch(r'(\d+)(>=|>)p(>=|>)(\d+)', s)
        if m:
            hi = int(m.group(1)) - (1 if m.group(2) == '>' else 0)
            lo = int(m.group(4)) + (1 if m.group(3) == '>' else 0)
            return {'min_p': lo, 'max_p': hi} if lo <= hi else None
        m = re.fullmatch(r'(\d+)(?:-|\.\.)(\d+)', s)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            return {'min_p': lo, 'max_p': hi} if lo <= hi else None
        m = re.fullmatch(r'p?(>=|>|<=|<|==|=)(\d+)', s)
        if m:
            op, n = m.group(1), int(m.group(2))
            if op == '>=':
                return {'min_p': n}
            if op == '>':
                return {'min_p': n + 1}
            if op == '<=':
                return {'max_p': n}
            if op == '<':
                return {'max_p': n - 1}
            return {'min_p': n, 'max_p': n}
        if re.fullmatch(r'\d+', s):
            n = int(s)
            return {'min_p': n, 'max_p': n}
        return None

    def _open_cond_range_prompt(self, target: str | tuple, initial: dict | None = None) -> None:
        self.cond_range_active = True
        self.cond_range_target = target
        self.cond_range_buf = (
            self._format_cond_expr(initial).lower() if initial else f"{self.cond_p}<=p<={self.cond_p}"
        )

    def _commit_cond_range(self) -> None:
        parsed = self._parse_cond_expr(self.cond_range_buf)
        target = self.cond_range_target
        if parsed is None:
            self.set_status("Invalid range! Use e.g. 2<=p<=13, 2-13, p>=5, p<=9, p==3, always", duration=4.5)
            return
        self.cond_range_active = False
        self.cond_range_target = None
        if isinstance(target, tuple) and target[0] == 'cell':
            ckey = target[1]
            conds = self._current_room().setdefault('tile_conds', {})
            if parsed:
                conds[ckey] = parsed
                self.set_status(f"Cell {ckey}: Show if {self._format_cond_expr(parsed)}")
            else:
                conds.pop(ckey, None)
                self.set_status(f"Cell {ckey}: Always Show")
        elif target == 'trig':
            if parsed:
                self.custom_cond = parsed
                self.trig_cond_op = 'range'
                self.set_status(f"Trigger Show if {self._format_cond_expr(parsed)}")
            else:
                self.trig_cond_op = 'always'
                self.set_status("Trigger Show: Always")
        else:
            if parsed:
                self.custom_cond = parsed
                self.cond_op = 'range'
                self.tile_cond_mode = True
                self.set_status(f"Tile Show if {self._format_cond_expr(parsed)} (True=Visible)")
            else:
                self.tile_cond_mode = False
                self.set_status("Tile Show: Always (Cond OFF)")

    def _apply_story_tag_to_selection(self, clear: bool = False) -> None:
        rooms = self._current_map()['rooms']
        targets = [r for r in self.selected_rooms if r in rooms]
        if not targets and self.selected_room_for_place in rooms:
            targets = [self.selected_room_for_place]
        if not targets:
            return
        for rid in targets:
            rooms[rid]['story_ch'] = None if clear else self.batch_ch
            rooms[rid]['story_wave'] = None if clear else self.batch_wave
        self._sync_room_story_defaults()
        if clear:
            self.set_status(f"Cleared Ch/Wv designation on {len(targets)} stage(s)")
        else:
            self.set_status(f"Set {len(targets)} stage(s) to Ch {self.batch_ch}, Wave {self.batch_wave}")

    def _cycle_room(self, step: int) -> None:
        ids = [rid for rid, _ in self._sorted_room_items(self._current_map())]
        if ids:
            idx = (ids.index(self.current_room_id) + step) % len(ids) if self.current_room_id in ids else 0
            self.current_room_id = ids[idx]
            self._sync_room_story_defaults()

    def _create_room(self) -> None:
        m = self._current_map()
        rid = self._next_unique_name('room', m['rooms'])
        tlist = self._tile_ids()
        base = tlist[0] if tlist else 'stone'
        m['rooms'][rid] = {
            'title': rid.replace('_', ' ').title(),
            'grid_pos': None,
            'tiles': _make_blank_room_grid(base, with_border=True),
            'layers': [],
            'triggers': [],
            'warps': [],
            'tile_conds': {},
            'story_events': [],
            'story_ch': None,
            'story_wave': None,
        }
        self.current_room_id = rid
        self.selected_room_for_place = rid
        self.selected_rooms = {rid}
        self._sync_room_story_defaults()
        self.set_status(f"Created room '{rid}' in {self.map_id}")

    def _delete_room(self, rid: str) -> None:
        m = self._current_map()
        if len(m['rooms']) <= 1:
            self.set_status("Cannot delete the last room in a map.")
            return
        if rid not in m['rooms']:
            return
        m['rooms'].pop(rid, None)
        m['blocked_links'] = [lid for lid in m.get('blocked_links', []) if rid not in lid.split('|')]
        m['link_conds'] = {k: v for k, v in m.get('link_conds', {}).items() if rid not in k.split('|')}
        if self.current_room_id == rid:
            self.current_room_id = next(iter(m['rooms']))
        if self.selected_room_for_place == rid:
            self.selected_room_for_place = next(iter(m['rooms']))
        if m.get('start_room') == rid:
            m['start_room'] = next(iter(m['rooms']))
        self.set_status(f"Deleted room '{rid}'")

    def _delete_current_room(self) -> None:
        self._delete_room(self.current_room_id)

    def _duplicate_room(self, rid: str) -> None:
        import copy
        m = self._current_map()
        if rid not in m['rooms']:
            return
        new_id = self._next_unique_name(f"{rid}_copy", m['rooms'])
        cloned = copy.deepcopy(m['rooms'][rid])
        cloned['title'] = new_id.replace('_', ' ').title()
        cloned['grid_pos'] = None
        m['rooms'][new_id] = cloned
        self.selected_room_for_place = new_id
        self.set_status(f"Duplicated room '{rid}' -> '{new_id}'")

    def _fill_room_base(self) -> None:
        if self.macro_layer == 'tile':
            room = self._current_room()
            if self.macro_z == 0:
                for y in range(1, ROOM_ROWS - 1):
                    for x in range(1, ROOM_COLS - 1):
                        room['tiles'][y][x] = self.macro_tile_id
                self.set_status(f"Filled Z0 interior with '{self.macro_tile_id}'")
            else:
                layers = room.get('layers', [])
                if self.macro_z - 1 < len(layers):
                    layers[self.macro_z - 1] = [[None for _ in range(ROOM_COLS)] for _ in range(ROOM_ROWS)]
                self.set_status(f"Cleared Z{self.macro_z} overlay layer")

    def _start_room_rename(self, rid: str | None = None) -> None:
        target = rid if rid and rid in self._current_map()['rooms'] else self.current_room_id
        self._rename_target_room = target
        self.room_rename_active = True
        self.room_rename_buf = target

    def _commit_room_rename(self) -> None:
        new_id = self.room_rename_buf.strip().replace(' ', '_')
        self.room_rename_active = False
        m = self._current_map()
        old_id = self._rename_target_room if self._rename_target_room in m['rooms'] else self.current_room_id
        self._rename_target_room = None
        if not new_id or new_id == old_id or new_id in m['rooms']:
            return
        rm = m['rooms'].pop(old_id)
        rm['title'] = new_id.replace('_', ' ').title()
        m['rooms'][new_id] = rm
        if m.get('start_room') == old_id:
            m['start_room'] = new_id
        if self.selected_room_for_place == old_id:
            self.selected_room_for_place = new_id
        m['blocked_links'] = [
            self._link_id(*(new_id if p == old_id else p for p in lid.split('|')))
            for lid in m.get('blocked_links', [])
        ]
        m['link_conds'] = {
            self._link_id(*(new_id if p == old_id else p for p in lid.split('|'))): cond
            for lid, cond in m.get('link_conds', {}).items()
        }
        # Update warp targets pointing to renamed room
        for w in self.worlds.values():
            for mp in w['maps'].values():
                for r in mp['rooms'].values():
                    for wp in r.get('warps', []):
                        tgt = wp.get('target')
                        if tgt and tgt.get('world') == self.world_num and tgt.get('map') == self.map_id and tgt.get('room') == old_id:
                            tgt['room'] = new_id
        if self.current_room_id == old_id:
            self.current_room_id = new_id
        self.set_status(f"Renamed room '{old_id}' -> '{new_id}'")

    # ------------------------------------------------------------------
    # TAB 2: SUPER-MACRO MODE (INFINITE OVERWORLD + SUB-MAPS + WARP LINKER)
    # ------------------------------------------------------------------
    def center_camera(self) -> None:
        rooms = self._current_map()['rooms']
        coords = [r['grid_pos'] for r in rooms.values() if r.get('grid_pos')]
        if not coords:
            self.cam_x, self.cam_y = -2.5, -2.0
            return
        cx = sum(c[0] for c in coords) / len(coords)
        cy = sum(c[1] for c in coords) / len(coords)
        self.cam_x = cx - 2.2
        self.cam_y = cy - 1.6

    def _create_submap(self) -> None:
        w = self._current_world()
        mid = self._next_unique_name('submap', w['maps'])
        tlist = self._tile_ids()
        base = tlist[0] if tlist else 'stone'
        w['maps'][mid] = {
            'title': mid.replace('_', ' ').title(),
            'start_room': 'entry',
            'blocked_links': [],
            'link_conds': {},
            'rooms': {
                'entry': {
                    'title': f'{mid.title()} Entry',
                    'grid_pos': [0, 0],
                    'tiles': _make_blank_room_grid(base, with_border=True),
                    'layers': [],
                    'triggers': [],
                    'warps': [],
                    'tile_conds': {},
                    'story_events': [],
                    'story_ch': None,
                    'story_wave': None,
                },
            },
        }
        self.map_id = mid
        self.current_room_id = 'entry'
        self.selected_room_for_place = 'entry'
        self.selected_rooms = {'entry'}
        self.selected_warp_id = None
        self._sync_room_story_defaults()
        self.center_camera()
        self.set_status(f"Created sub-map '{mid}'")

    def _cycle_map(self, step: int) -> None:
        mids = list(self._current_world()['maps'].keys())
        if mids:
            idx = (mids.index(self.map_id) + step) % len(mids)
            self.map_id = mids[idx]
            self.current_room_id = next(iter(self._current_map()['rooms']))
            self.selected_room_for_place = self.current_room_id
            self.selected_rooms = {self.current_room_id}
            self.selected_warp_id = None
            self._sync_room_story_defaults()
            self.center_camera()

    def _start_map_rename(self) -> None:
        self.map_rename_active = True
        self.map_rename_buf = self.map_id

    def _commit_map_rename(self) -> None:
        new_id = self.map_rename_buf.strip().replace(' ', '_')
        self.map_rename_active = False
        w = self._current_world()
        old_id = self.map_id
        if not new_id or new_id == old_id or new_id in w['maps']:
            return
        mp = w['maps'].pop(old_id)
        mp['title'] = new_id.replace('_', ' ').title()
        w['maps'][new_id] = mp
        if w.get('start_map') == old_id:
            w['start_map'] = new_id
        for wobj in self.worlds.values():
            for mpobj in wobj['maps'].values():
                for r in mpobj['rooms'].values():
                    for wp in r.get('warps', []):
                        tgt = wp.get('target')
                        if tgt and tgt.get('world') == self.world_num and tgt.get('map') == old_id:
                            tgt['map'] = new_id
        self.map_id = new_id
        self.set_status(f"Renamed map '{old_id}' -> '{new_id}'")

    def _delete_current_map(self) -> None:
        w = self._current_world()
        if len(w['maps']) <= 1:
            self.set_status("Cannot delete the only map in a world.")
            return
        old = self.map_id
        w['maps'].pop(old, None)
        self.map_id = next(iter(w['maps']))
        if w.get('start_map') == old:
            w['start_map'] = self.map_id
        self.current_room_id = next(iter(self._current_map()['rooms']))
        self.selected_room_for_place = self.current_room_id
        self.center_camera()
        self.set_status(f"Deleted map '{old}'")

    def _super_layout(self, w: int, h: int) -> dict:
        sb = pg.Rect(16, 54, 260, h - 72)
        bar = pg.Rect(sb.right + 16, 54, w - sb.right - 32, 40)
        grid_area = pg.Rect(sb.right + 16, 102, w - sb.right - 32, h - 120)
        cw = int(146 * self.grid_zoom)
        ch = int(72 * self.grid_zoom)
        return {'sb': sb, 'bar': bar, 'area': grid_area, 'cw': cw, 'ch': ch}

    def _link_id(self, r1: str, r2: str) -> str:
        return '|'.join(sorted((r1, r2)))

    def _begin_link_warp(self) -> None:
        if not (self.selected_room_for_place and self.selected_warp_id):
            return
        self.linking_source = (self.world_num, self.map_id, self.selected_room_for_place, self.selected_warp_id)
        self.set_status("Pick destination room (you can switch World/Map first!)", 6.0)

    def _finalize_warp_target(self, tx: int, ty: int) -> None:
        if not (self.linking_source and self.tile_pick_target):
            return
        sw, sm, sr, swp_id = self.linking_source
        tw, tm, tr = self.tile_pick_target
        src_room = self.worlds[sw]['maps'][sm]['rooms'][sr]
        dst_room = self.worlds[tw]['maps'][tm]['rooms'][tr]

        src_wp = next((w for w in src_room['warps'] if w['id'] == swp_id), None)
        if src_wp:
            src_wp['target'] = {'world': tw, 'map': tm, 'room': tr, 'x': tx, 'y': ty}
            if self.two_way_link:
                dst_wp = next((w for w in dst_room['warps'] if w['x'] == tx and w['y'] == ty), None)
                if dst_wp is None:
                    dst_wp = {
                        'id': self._next_unique_name('w', {w['id'] for w in dst_room['warps']}),
                        'x': tx,
                        'y': ty,
                        'label': src_wp.get('label', 'Stairs'),
                        'target': None,
                    }
                    dst_room['warps'].append(dst_wp)
                dst_wp['target'] = {'world': sw, 'map': sm, 'room': sr, 'x': src_wp['x'], 'y': src_wp['y']}
            self.set_status(f"Linked {sr}({src_wp['x']},{src_wp['y']}) -> {tm}/{tr}({tx},{ty})")
        self.linking_source = None
        self.tile_pick_target = None

    def _draw_super(self, screen: pg.Surface, w: int, h: int, mouse_pos: tuple[int, int]) -> list[tuple[Button, callable]]:
        lo = self._super_layout(w, h)
        actions: list[tuple[Button, callable]] = []
        mdata = self._current_map()
        rooms = mdata['rooms']

        # Top Map Layer Bar
        bar = lo['bar']
        pg.draw.rect(screen, BG_PANEL, bar, border_radius=6)
        b_mp = Button((bar.x + 8, bar.y + 6, 26, 28), "<")
        b_mn = Button((bar.x + 38, bar.y + 6, 26, 28), ">")
        actions.extend([(b_mp, lambda: self._cycle_map(-1)), (b_mn, lambda: self._cycle_map(+1))])

        map_lbl = f"Map: {self.map_id} ({len(rooms)} rms)"
        screen.blit(self.font_title.render(map_lbl, True, TEXT_CYAN), (bar.x + 72, bar.y + 9))

        lg_lbl = f"Open if P>={self.link_gate_p}" if self.link_gate_mode else "Link: Open/Blk"
        b_lg = Button((bar.x + 292, bar.y + 6, 128, 28), lg_lbl, active=self.link_gate_mode)
        b_lgm = Button((bar.x + 424, bar.y + 6, 26, 28), "-")
        b_lgp = Button((bar.x + 454, bar.y + 6, 26, 28), "+")
        actions.extend([
            (b_lg, lambda: setattr(self, 'link_gate_mode', not self.link_gate_mode)),
            (b_lgm, lambda: setattr(self, 'link_gate_p', max(0, self.link_gate_p - 1))),
            (b_lgp, lambda: setattr(self, 'link_gate_p', min(32, self.link_gate_p + 1))),
        ])

        bx = bar.right - 504
        b_mren = Button((bx, bar.y + 6, 102, 28),
                        self.map_rename_buf + "_" if self.map_rename_active else "Rename Map",
                        active=self.map_rename_active)
        b_mnew = Button((bx + 108, bar.y + 6, 82, 28), "+ Map")
        b_mdel = Button((bx + 196, bar.y + 6, 74, 28), "Del Map", bg=(110, 44, 52))
        b_ctr = Button((bx + 276, bar.y + 6, 72, 28), "Center")
        b_zm_out = Button((bx + 354, bar.y + 6, 30, 28), "-")
        b_zm_in = Button((bx + 388, bar.y + 6, 30, 28), "+")
        b_cancel = Button((bx + 424, bar.y + 6, 74, 28), "Cancel" if self.linking_source else "New Rm",
                          bg=(150, 62, 68) if self.linking_source else BG_CARD)
        actions.extend([
            (b_mren, self._start_map_rename),
            (b_mnew, self._create_submap),
            (b_mdel, self._delete_current_map),
            (b_ctr, self.center_camera),
            (b_zm_out, lambda: setattr(self, 'grid_zoom', max(0.55, round(self.grid_zoom - 0.15, 2)))),
            (b_zm_in, lambda: setattr(self, 'grid_zoom', min(1.6, round(self.grid_zoom + 0.15, 2)))),
            (b_cancel, (lambda: setattr(self, 'linking_source', None)) if self.linking_source else self._create_room),
        ])

        # Left sidebar: Rooms + Sort dropdown + Portals inside selected room
        sb = lo['sb']
        pg.draw.rect(screen, BG_PANEL, sb, border_radius=8)
        pg.draw.rect(screen, BORDER, sb, width=1, border_radius=8)
        screen.blit(self.font_title.render("Map Rooms", True, TEXT_MAIN), (sb.x + 12, sb.y + 8))

        sort_lbl = dict(self.SORT_OPTIONS).get(self.sort_mode, 'Default')
        sbtn = Button((sb.x + 106, sb.y + 6, sb.width - 114, 24), f"Sort: {sort_lbl} v", active=self.sort_dropdown_open)
        self._sort_btn_rect = sbtn.rect
        actions.append((sbtn, lambda: setattr(self, 'sort_dropdown_open', not self.sort_dropdown_open)))

        room_list_top = sb.y + 36
        room_list_bottom = sb.y + (sb.height // 2) - 44
        self._super_room_list_rect = pg.Rect(sb.x + 4, room_list_top, sb.width - 8, room_list_bottom - room_list_top)
        room_step = 42
        self._super_room_vis = max(1, (room_list_bottom - room_list_top) // room_step)
        room_items = self._sorted_room_items(mdata)
        self.super_room_scroll = max(0, min(max(0, len(room_items) - self._super_room_vis), self.super_room_scroll))
        self._super_room_rects = []
        for idx, (rid, rdata) in enumerate(room_items[self.super_room_scroll:self.super_room_scroll + self._super_room_vis]):
            rr = pg.Rect(sb.x + 10, room_list_top + idx * room_step, sb.width - 26, 36)
            sel = (rid == self.selected_room_for_place) or (rid in self.selected_rooms)
            pg.draw.rect(screen, (52, 74, 112) if sel else BG_CARD, rr, border_radius=5)
            pg.draw.rect(screen, TEXT_GOLD if rid == self.selected_room_for_place else (TEXT_CYAN if rid in self.selected_rooms else BORDER), rr, width=1, border_radius=5)
            thumb = self._render_room_thumbnail(rdata, (40, 20))
            screen.blit(thumb, (rr.x + 6, rr.y + 8))
            gp = rdata.get('grid_pos')
            pos_str = f"({gp[0]},{gp[1]})" if gp else "(unplaced)"
            rch = rdata.get('story_ch')
            rwv = rdata.get('story_wave')
            ch_str = f" [Ch{rch}" + (f"W{rwv}]" if rwv is not None else "]") if rch is not None else ""
            star = "* " if mdata.get('start_room') == rid else ""
            screen.blit(self.font_small.render(f"{star}{rid}", True, TEXT_MAIN), (rr.x + 52, rr.y + 4))
            screen.blit(self.font_small.render(f"{pos_str}{ch_str}", True, TEXT_GOLD if ch_str else TEXT_MUTED), (rr.x + 52, rr.y + 19))
            self._super_room_rects.append((rr, rid))
        self._draw_scrollbar(screen, self._super_room_list_rect, self.super_room_scroll, self._super_room_vis, len(room_items))

        b_start = Button((sb.x + 10, room_list_bottom + 4, 116, 24), "Set Start")
        b_edit = Button((sb.x + 132, room_list_bottom + 4, 118, 24), "Edit in Macro")
        actions.extend([(b_start, self._set_selected_start), (b_edit, self._edit_selected_in_macro)])

        ty_bar = room_list_bottom + 32
        n_sel = len([r for r in self.selected_rooms if r in rooms]) or (1 if self.selected_room_for_place in rooms else 0)
        b_bcm = Button((sb.x + 10, ty_bar, 22, 22), "-")
        b_bcp = Button((sb.x + 70, ty_bar, 22, 22), "+")
        b_bwm = Button((sb.x + 96, ty_bar, 22, 22), "-")
        b_bwp = Button((sb.x + 150, ty_bar, 22, 22), "+")
        b_bap = Button((sb.x + 176, ty_bar, 44, 22), f"Set({n_sel})", bg=(46, 86, 136))
        b_bcl = Button((sb.x + 224, ty_bar, 26, 22), "Clr", bg=(105, 48, 56))
        actions.extend([
            (b_bcm, lambda: setattr(self, 'batch_ch', max(0, self.batch_ch - 1))),
            (b_bcp, lambda: setattr(self, 'batch_ch', min(32, self.batch_ch + 1))),
            (b_bwm, lambda: setattr(self, 'batch_wave', max(1, self.batch_wave - 1))),
            (b_bwp, lambda: setattr(self, 'batch_wave', min(15, self.batch_wave + 1))),
            (b_bap, lambda: self._apply_story_tag_to_selection(clear=False)),
            (b_bcl, lambda: self._apply_story_tag_to_selection(clear=True)),
        ])
        screen.blit(self.font_small.render(f"Ch{self.batch_ch}", True, TEXT_GOLD), (sb.x + 35, ty_bar + 4))
        screen.blit(self.font_small.render(f"W{self.batch_wave}", True, TEXT_CYAN), (sb.x + 121, ty_bar + 4))

        # Bottom half of sidebar: Warps / Portals inside selected room
        warp_top = room_list_bottom + 60
        pg.draw.line(screen, BORDER, (sb.x + 10, warp_top), (sb.right - 10, warp_top), 1)
        sel_rid = self.selected_room_for_place if self.selected_room_for_place in rooms else self.current_room_id
        warps = rooms.get(sel_rid, {}).get('warps', [])
        screen.blit(self.font_title.render(f"Portals ({sel_rid})", True, TEXT_PURPLE), (sb.x + 12, warp_top + 6))

        warp_list_top = warp_top + 32
        warp_list_bottom = sb.bottom - 72
        self._super_warp_list_rect = pg.Rect(sb.x + 4, warp_list_top, sb.width - 8, warp_list_bottom - warp_list_top)
        warp_step = 40
        self._super_warp_vis = max(1, (warp_list_bottom - warp_list_top) // warp_step)
        self.super_warp_scroll = max(0, min(max(0, len(warps) - self._super_warp_vis), self.super_warp_scroll))
        self._super_warp_rects = []
        for idx, wp in enumerate(warps[self.super_warp_scroll:self.super_warp_scroll + self._super_warp_vis]):
            wr = pg.Rect(sb.x + 10, warp_list_top + idx * warp_step, sb.width - 26, 36)
            wsel = (wp['id'] == self.selected_warp_id)
            pg.draw.rect(screen, (68, 48, 96) if wsel else BG_CARD, wr, border_radius=5)
            pg.draw.rect(screen, TEXT_GOLD if wsel else BORDER, wr, width=1, border_radius=5)
            tgt = wp.get('target')
            t_str = f"-> W{tgt['world']} {tgt['map']}/{tgt['room']}" if tgt else "-> (unlinked)"
            screen.blit(self.font_small.render(f"{wp.get('label', 'Warp')} @ ({wp['x']},{wp['y']})", True, TEXT_MAIN), (wr.x + 8, wr.y + 4))
            screen.blit(self.font_small.render(t_str, True, TEXT_GREEN if tgt else TEXT_RED), (wr.x + 8, wr.y + 19))
            self._super_warp_rects.append((wr, wp['id']))
        self._draw_scrollbar(screen, self._super_warp_list_rect, self.super_warp_scroll, self._super_warp_vis, len(warps))

        b_2way = Button((sb.x + 10, sb.bottom - 68, sb.width - 20, 26),
                        f"Two-Way Auto-Link: {'ON' if self.two_way_link else 'OFF'}",
                        active=self.two_way_link)
        b_link = Button((sb.x + 10, sb.bottom - 36, sb.width - 20, 28),
                        "Link Selected Portal ->", bg=(88, 52, 134), hover=(114, 68, 170))
        actions.extend([
            (b_2way, lambda: setattr(self, 'two_way_link', not self.two_way_link)),
            (b_link, self._begin_link_warp),
        ])

        # Infinite Pannable Grid Viewport
        ga = lo['area']
        pg.draw.rect(screen, BG_PANEL, ga, border_radius=8)
        prev_clip = screen.get_clip()
        screen.set_clip(ga.inflate(-4, -4))

        placed: dict[tuple[int, int], str] = {
            (r['grid_pos'][0], r['grid_pos'][1]): rid
            for rid, r in rooms.items() if r.get('grid_pos')
        }
        cw, ch = lo['cw'], lo['ch']
        gap = max(6, int(10 * self.grid_zoom))
        gx_min = int(self.cam_x) - 1
        gx_max = int(self.cam_x + ga.width / max(1, cw)) + 2
        gy_min = int(self.cam_y) - 1
        gy_max = int(self.cam_y + ga.height / max(1, ch)) + 2

        self._super_cells = []
        self._super_links = []
        for gy in range(gy_min, gy_max):
            for gx in range(gx_min, gx_max):
                sx = ga.x + int((gx - self.cam_x) * cw)
                sy = ga.y + int((gy - self.cam_y) * ch)
                cr = pg.Rect(sx, sy, cw - gap, ch - gap)
                rid = placed.get((gx, gy))
                is_sel = (rid is not None and (rid == self.selected_room_for_place or rid in self.selected_rooms))
                is_start = (rid is not None and rid == mdata.get('start_room'))
                if rid:
                    screen.blit(self._render_room_thumbnail(rooms[rid], cr.size), cr.topleft)
                    bcol = TEXT_GOLD if is_start else (TEXT_CYAN if is_sel else TEXT_MAIN)
                    pg.draw.rect(screen, bcol, cr, width=(3 if (is_start or is_sel) else 1), border_radius=4)
                    rc = rooms[rid].get('story_ch')
                    rw = rooms[rid].get('story_wave')
                    ctag = f" [C{rc}" + (f".{rw}]" if rw is not None else "]") if rc is not None else ""
                    badge = self.font_small.render(f"{'* ' if is_start else ''}{rid}{ctag}", True, TEXT_MAIN)
                    pg.draw.rect(screen, (14, 18, 26), (cr.x + 4, cr.y + 4, badge.get_width() + 8, 16), border_radius=3)
                    screen.blit(badge, (cr.x + 8, cr.y + 5))
                else:
                    pg.draw.rect(screen, BG_DARK, cr, border_radius=4)
                    pg.draw.rect(screen, (42, 50, 68), cr, width=1, border_radius=4)
                    if cr.collidepoint(mouse_pos):
                        coord = self.font_small.render(f"({gx},{gy})", True, TEXT_MUTED)
                        screen.blit(coord, coord.get_rect(center=cr.center))
                self._super_cells.append((cr, gx, gy, rid))

        blocked = set(mdata.get('blocked_links', []))
        link_conds = mdata.get('link_conds', {})
        for (gx, gy), rid in placed.items():
            sx = ga.x + int((gx - self.cam_x) * cw)
            sy = ga.y + int((gy - self.cam_y) * ch)
            cr = pg.Rect(sx, sy, cw - gap, ch - gap)
            for nx_off, ny_off in ((1, 0), (0, 1)):
                if (gx + nx_off, gy + ny_off) not in placed:
                    continue
                lid = self._link_id(rid, placed[(gx + nx_off, gy + ny_off)])
                lr = (pg.Rect(cr.right - 2, cr.centery - 9, gap + 4, 18) if nx_off
                      else pg.Rect(cr.centerx - 9, cr.bottom - 2, 18, gap + 4))
                lcond = link_conds.get(lid)
                lcol = TEXT_RED if lid in blocked else (TEXT_GOLD if lcond else TEXT_GREEN)
                pg.draw.rect(screen, lcol, lr, border_radius=3)
                if lcond and lcond.get('min_p') is not None:
                    gt = self.font_small.render(str(lcond['min_p']), True, (12, 16, 22))
                    screen.blit(gt, gt.get_rect(center=lr.center))
                self._super_links.append((lr, lid))

        screen.set_clip(prev_clip)
        pg.draw.rect(screen, TEXT_PURPLE if self.linking_source else BORDER, ga, width=(2 if self.linking_source else 1), border_radius=8)

        hint_text = (
            "LINKING MODE: Click the destination Room on any World/Map (or Cancel / Esc)"
            if self.linking_source else
            "Pan: Middle-drag / Arrows / Shift+Drag  |  Zoom: Wheel  |  Left: Place/Swap  |  Right: Unplace"
        )
        hint_col = TEXT_GOLD if self.linking_source else TEXT_MUTED
        hs = self.font_small.render(hint_text, True, hint_col)
        pg.draw.rect(screen, (14, 18, 26), (ga.x + 10, ga.bottom - 24, hs.get_width() + 12, 20), border_radius=4)
        screen.blit(hs, (ga.x + 16, ga.bottom - 21))

        # Modal Destination Tile Picker when picking exact spawn tile inside target room
        self._tile_picker_rect = None
        if self.tile_pick_target:
            tw, tm, tr = self.tile_pick_target
            dst_room = self.worlds[tw]['maps'][tm]['rooms'][tr]
            overlay = pg.Surface((w, h), pg.SRCALPHA)
            overlay.fill((10, 14, 22, 190))
            screen.blit(overlay, (0, 0))
            ts = 28
            mw, mh = ROOM_COLS * ts + 32, ROOM_ROWS * ts + 74
            modal = pg.Rect((w - mw) // 2, (h - mh) // 2, mw, mh)
            pg.draw.rect(screen, BG_PANEL, modal, border_radius=10)
            pg.draw.rect(screen, TEXT_GOLD, modal, width=2, border_radius=10)
            msg = f"Click Destination Tile in W{tw} {tm}/{tr}  [Esc to Cancel]"
            screen.blit(self.font_title.render(msg, True, TEXT_GOLD), (modal.x + 16, modal.y + 12))
            grid_r = pg.Rect(modal.x + 16, modal.y + 44, ROOM_COLS * ts, ROOM_ROWS * ts)
            screen.blit(self._render_room_thumbnail(dst_room, grid_r.size), grid_r.topleft)
            for gy in range(ROOM_ROWS):
                for gx in range(ROOM_COLS):
                    pg.draw.rect(screen, (40, 48, 66), (grid_r.x + gx * ts, grid_r.y + gy * ts, ts, ts), width=1)
            if grid_r.collidepoint(mouse_pos):
                tx = (mouse_pos[0] - grid_r.x) // ts
                ty = (mouse_pos[1] - grid_r.y) // ts
                pg.draw.rect(screen, TEXT_CYAN, (grid_r.x + tx * ts, grid_r.y + ty * ts, ts, ts), width=2)
            self._tile_picker_rect = (grid_r, ts)

        for btn, _ in actions:
            btn.draw(screen, self.font_small, mouse_pos)
        return actions

    def _set_selected_start(self) -> None:
        m = self._current_map()
        if self.selected_room_for_place in m['rooms']:
            m['start_room'] = self.selected_room_for_place
            self.set_status(f"Start room in {self.map_id} set to '{self.selected_room_for_place}'")

    def _edit_selected_in_macro(self) -> None:
        if self.selected_room_for_place in self._current_map()['rooms']:
            self.current_room_id = self.selected_room_for_place
            self._sync_room_story_defaults()
            self.tab = 1

    # ------------------------------------------------------------------
    # CONTEXT MENUS & SORT DROPDOWN
    # ------------------------------------------------------------------
    def _open_context_menu(self, pos: tuple[int, int], items: list[tuple]) -> None:
        clean = [it for it in items if it]
        if not clean:
            return
        self.sort_dropdown_open = False
        self.context_menu = {'pos': pos, 'items': clean, 'rects': []}

    def _draw_overlays(self, screen: pg.Surface, w: int, h: int, mouse_pos: tuple[int, int]) -> None:
        if self.sort_dropdown_open and self.tab == 2:
            br = self._sort_btn_rect
            row_h = 26
            dh = len(self.SORT_OPTIONS) * row_h + 8
            dw = max(150, br.width + 18)
            dx = min(w - dw - 8, max(8, br.x))
            dy = min(h - dh - 8, br.bottom + 2)
            box = pg.Rect(dx, dy, dw, dh)
            pg.draw.rect(screen, (18, 22, 32), box, border_radius=6)
            pg.draw.rect(screen, TEXT_CYAN, box, width=1, border_radius=6)
            self._sort_option_rects = []
            for idx, (sk, slbl) in enumerate(self.SORT_OPTIONS):
                rr = pg.Rect(box.x + 4, box.y + 4 + idx * row_h, dw - 8, row_h - 2)
                hov = rr.collidepoint(mouse_pos)
                sel = (sk == self.sort_mode)
                if sel or hov:
                    pg.draw.rect(screen, (52, 74, 112) if sel else (46, 56, 78), rr, border_radius=4)
                col = TEXT_GOLD if sel else TEXT_MAIN
                screen.blit(self.font_small.render(slbl, True, col), (rr.x + 8, rr.y + 5))
                self._sort_option_rects.append((rr, sk))

        if self.context_menu:
            items = self.context_menu['items']
            row_h = 26
            mw = max(185, max(self.font_small.size(lbl)[0] + 24 for lbl, *_ in items))
            mh = len(items) * row_h + 10
            mx = min(w - mw - 8, max(8, self.context_menu['pos'][0]))
            my = min(h - mh - 8, max(8, self.context_menu['pos'][1]))
            box = pg.Rect(mx, my, mw, mh)
            pg.draw.rect(screen, (18, 22, 32), box, border_radius=6)
            pg.draw.rect(screen, TEXT_GOLD, box, width=1, border_radius=6)
            rects = []
            for idx, item in enumerate(items):
                lbl, fn = item[0], item[1]
                fg = item[2] if len(item) > 2 else TEXT_MAIN
                rr = pg.Rect(box.x + 4, box.y + 5 + idx * row_h, mw - 8, row_h - 2)
                if rr.collidepoint(mouse_pos):
                    pg.draw.rect(screen, (56, 70, 98), rr, border_radius=4)
                screen.blit(self.font_small.render(lbl, True, fg), (rr.x + 8, rr.y + 4))
                rects.append((rr, fn))
            self.context_menu['rects'] = rects

        if self.cond_range_active:
            dim = pg.Surface((w, h), pg.SRCALPHA)
            dim.fill((10, 14, 22, 175))
            screen.blit(dim, (0, 0))
            mw, mh = 540, 128
            box = pg.Rect((w - mw) // 2, (h - mh) // 2, mw, mh)
            pg.draw.rect(screen, BG_PANEL, box, border_radius=10)
            pg.draw.rect(screen, TEXT_GOLD, box, width=2, border_radius=10)
            title = "Show if Progress Condition (True = Visible, False = Hidden)"
            screen.blit(self.font_title.render(title, True, TEXT_GOLD), (box.x + 18, box.y + 14))
            inp = pg.Rect(box.x + 18, box.y + 46, mw - 36, 34)
            pg.draw.rect(screen, BG_DARK, inp, border_radius=6)
            pg.draw.rect(screen, TEXT_CYAN, inp, width=2, border_radius=6)
            screen.blit(self.font_reg.render(self.cond_range_buf + "_", True, TEXT_MAIN), (inp.x + 10, inp.y + 8))
            hint = "Examples: 2<=p<=13 | 2-13 | p>=5 | p<=9 | p==3 | always   [Enter=Apply, Esc=Cancel]"
            screen.blit(self.font_small.render(hint, True, TEXT_MUTED), (box.x + 18, box.y + 94))

    def _open_micro_asset_menu(self, pos: tuple[int, int], tid: str) -> None:
        self.selected_asset = tid
        meta = self.tileset[tid]
        solid_lbl = "Set Walkable" if meta.get('solid') else "Set Solid"
        cat_lbl = "Convert to Tile" if meta.get('category') == 'sprite' else "Convert to Sprite"
        self._open_context_menu(pos, [
            (f"Select '{tid}'", lambda t=tid: setattr(self, 'selected_asset', t)),
            (f"Rename '{tid}'", self._start_asset_rename),
            (solid_lbl, lambda m=meta: m.update(solid=not m.get('solid', False))),
            (cat_lbl, self._toggle_asset_category),
            (f"Duplicate '{tid}'", lambda t=tid: self._duplicate_asset(t)),
            ("Flip Horizontally", lambda t=tid: self._flip_asset_h(t)),
            ("Clear Pixels", lambda t=tid: self.surfaces[t].fill((0, 0, 0, 0)), TEXT_GOLD),
            (f"Delete '{tid}'", self._delete_selected_asset, TEXT_RED),
        ])

    def _open_micro_canvas_menu(self, pos: tuple[int, int], px: int, py: int) -> None:
        tid = self.selected_asset
        surf = self.surfaces[tid]
        self._open_context_menu(pos, [
            ("Pick Color (Dropper)", lambda: self._micro_pick_color(px, py)),
            ("Flood Fill (Bucket)", lambda: self._flood_fill(surf, px, py, (*self.palette[self.palette_idx], 255))),
            ("Flip Canvas H", lambda t=tid: self._flip_asset_h(t)),
            ("Erase Pixel", lambda: self._apply_micro_paint(px, py, erase=True), TEXT_GOLD),
            ("Clear Entire Canvas", lambda t=tid: self.surfaces[t].fill((0, 0, 0, 0)), TEXT_RED),
        ])

    def _micro_pick_color(self, px: int, py: int) -> None:
        c = self.surfaces[self.selected_asset].get_at((px, py))
        if c.a > 0:
            self.palette[self.palette_idx] = (c.r, c.g, c.b)

    def _open_macro_tile_menu(self, pos: tuple[int, int], tid: str) -> None:
        self.macro_tile_id = tid
        self.selected_asset = tid
        meta = self.tileset[tid]
        self._open_context_menu(pos, [
            (f"Use '{tid}' as Brush", lambda t=tid: setattr(self, 'macro_tile_id', t)),
            (f"Edit '{tid}' in Micro", self._edit_macro_tile_in_micro),
            (f"Rename '{tid}'", self._start_asset_rename),
            ("Set Walkable" if meta.get('solid') else "Set Solid", lambda m=meta: m.update(solid=not m.get('solid', False))),
            (f"Duplicate '{tid}'", lambda t=tid: self._duplicate_asset(t)),
            (f"Delete '{tid}'", self._delete_selected_asset, TEXT_RED),
        ])

    def _open_macro_cell_menu(self, pos: tuple[int, int], gx: int, gy: int) -> None:
        if not (0 <= gx < ROOM_COLS and 0 <= gy < ROOM_ROWS):
            return
        room = self._current_room()
        stack = self._room_tile_stack(room, gx, gy)
        top_tid = stack[-1] if stack else self.macro_tile_id
        conds = room.setdefault('tile_conds', {})
        ckey = f"{gx},{gy},{self.macro_z}"
        items: list[tuple] = []

        # Trigger options on cell
        trig = next((t for t in room.get('triggers', []) if t['x'] == gx and t['y'] == gy), None)
        if trig:
            def _cycle_tc(tr=trig):
                if 'min_p' in tr:
                    tr.pop('min_p', None)
                    tr['max_p'] = self.cond_p
                elif 'max_p' in tr:
                    tr.pop('max_p', None)
                else:
                    tr['min_p'] = self.cond_p
            items.append((f"Cycle Trig '{trig['key']}' Cond (P={self.cond_p})", _cycle_tc, TEXT_CYAN))
            items.append((f"Remove Trigger '{trig['key']}'", lambda: room.__setitem__('triggers', [t for t in room.get('triggers', []) if not (t['x'] == gx and t['y'] == gy)]), TEXT_RED))

        # Warp options on cell
        wp = next((w for w in room.get('warps', []) if w['x'] == gx and w['y'] == gy), None)
        if wp:
            def _link_wp(w_id=wp['id']):
                self.selected_room_for_place = self.current_room_id
                self.selected_warp_id = w_id
                self.tab = 2
            items.append((f"Link Warp '{wp['label']}' (Super)", _link_wp, TEXT_PURPLE))
            items.append((f"Remove Warp '{wp['label']}'", lambda: room.__setitem__('warps', [w for w in room.get('warps', []) if not (w['x'] == gx and w['y'] == gy)]), TEXT_RED))

        # Story event options on cell
        ev = next((e for e in room.get('story_events', []) if e['x'] == gx and e['y'] == gy), None)
        if ev:
            def _bump_ch(e_obj=ev):
                e_obj['ch'] = (int(e_obj.get('ch', 0)) + 1) % 33
            items.append((f"Next Chapter on Event (Ch {ev.get('ch', 0)}->+1)", _bump_ch, TEXT_GOLD))
            if ev.get('kind') in ('enemy', 'ambush'):
                def _bump_wv(e_obj=ev):
                    e_obj['wave'] = (int(e_obj.get('wave', 0)) + 1) % 16
                items.append((f"Next Wave on Event (Wv {ev.get('wave', 0)}->+1)", _bump_wv, TEXT_GOLD))
            items.append((f"Remove Story '{ev.get('kind')}'", lambda: room.__setitem__('story_events', [e for e in room.get('story_events', []) if not (e['x'] == gx and e['y'] == gy)]), TEXT_RED))

        # Tile & Condition & Z-layer actions (True = Visible, False = Hidden)
        items.append((f"Show if P=={self.cond_p} (Z{self.macro_z})", lambda: conds.__setitem__(ckey, {'min_p': self.cond_p, 'max_p': self.cond_p})))
        items.append((f"Show if P>={self.cond_p} (Z{self.macro_z})", lambda: conds.__setitem__(ckey, {'min_p': self.cond_p})))
        items.append((f"Show if P<={self.cond_p} (Z{self.macro_z})", lambda: conds.__setitem__(ckey, {'max_p': self.cond_p})))
        items.append((f"Show if Range (type a..b) (Z{self.macro_z})", lambda: self._open_cond_range_prompt(('cell', ckey), conds.get(ckey)), TEXT_CYAN))
        if ckey in conds:
            items.append((f"Clear Cond (Always Show, Z{self.macro_z})", lambda: conds.pop(ckey, None), TEXT_GOLD))
        items.append(("Layer Z +1" if self.macro_z < 8 else "Layer Z = 0", lambda: setattr(self, 'macro_z', min(8, self.macro_z + 1) if self.macro_z < 8 else 0)))
        if self.macro_z > 0:
            items.append(("Layer Z -1", lambda: setattr(self, 'macro_z', max(0, self.macro_z - 1))))
        if top_tid in self.tileset:
            items.append((f"Select '{top_tid}' Brush", lambda t=top_tid: setattr(self, 'macro_tile_id', t)))
            items.append((f"Edit '{top_tid}' in Micro", lambda t=top_tid: (setattr(self, 'macro_tile_id', t), self._edit_macro_tile_in_micro())))
            items.append((f"Rename Tile '{top_tid}'", lambda t=top_tid: (setattr(self, 'selected_asset', t), self._start_asset_rename())))
        items.append((f"Erase Tile (Z{self.macro_z})", lambda: self._erase_macro_tile(gx, gy), TEXT_RED))
        self._open_context_menu(pos, items)

    def _erase_macro_tile(self, gx: int, gy: int) -> None:
        prev = self.macro_layer
        prev_c = self.tile_cond_mode
        self.macro_layer = 'tile'
        self.tile_cond_mode = False
        self._apply_macro_paint(gx, gy, erase=True)
        self.macro_layer = prev
        self.tile_cond_mode = prev_c

    def _open_super_room_menu(self, pos: tuple[int, int], rid: str) -> None:
        mdata = self._current_map()
        if rid not in mdata['rooms']:
            return
        self.selected_room_for_place = rid
        if rid not in self.selected_rooms:
            self.selected_rooms.add(rid)
        rdata = mdata['rooms'][rid]
        def _sel_same_ch(r=rdata):
            ch_val = r.get('story_ch')
            if ch_val is not None:
                self.selected_rooms = {k for k, rm in mdata['rooms'].items() if rm.get('story_ch') == ch_val}
                self.set_status(f"Selected {len(self.selected_rooms)} stage(s) with Ch {ch_val}")
        def _tag_this():
            rdata['story_ch'] = self.batch_ch
            rdata['story_wave'] = self.batch_wave
            self._sync_room_story_defaults()
        items = [
            (f"Edit '{rid}' in Macro", self._edit_selected_in_macro),
            (f"Rename '{rid}'", lambda r=rid: self._start_room_rename(r)),
            ("Set Start Room", self._set_selected_start),
            (f"Designate Ch{self.batch_ch} W{self.batch_wave}", _tag_this, TEXT_CYAN),
            ("Toggle Multi-Select", lambda r=rid: self.selected_rooms.symmetric_difference_update({r})),
            (f"Select All Ch{rdata['story_ch']}" if rdata.get('story_ch') is not None else "Select All Rooms",
             _sel_same_ch if rdata.get('story_ch') is not None else (lambda: setattr(self, 'selected_rooms', set(mdata['rooms'])))),
            (f"Duplicate '{rid}'", lambda r=rid: self._duplicate_room(r)),
        ]
        if rdata.get('grid_pos'):
            def _center_on():
                gp = rdata['grid_pos']
                self.cam_x, self.cam_y = gp[0] - 2.2, gp[1] - 1.6
            items.append(("Center View on Stage", _center_on))
            items.append(("Unplace from Grid", lambda r=rdata: r.__setitem__('grid_pos', None), TEXT_GOLD))
        items.append((f"Delete '{rid}'", lambda r=rid: self._delete_room(r), TEXT_RED))
        self._open_context_menu(pos, items)

    def _open_super_warp_menu(self, pos: tuple[int, int], rid: str, wid: str) -> None:
        self.selected_room_for_place = rid
        self.selected_warp_id = wid
        room = self._current_map()['rooms'].get(rid, {})
        wp = next((w for w in room.get('warps', []) if w['id'] == wid), None)
        if not wp:
            return
        items = [
            ("Select Portal", lambda: setattr(self, 'selected_warp_id', wid)),
            ("Link Selected Portal ->", self._begin_link_warp, TEXT_PURPLE),
        ]
        if wp.get('target'):
            items.append(("Clear Link Target", lambda w=wp: w.__setitem__('target', None), TEXT_GOLD))
        items.append(("Delete Portal", lambda: room.__setitem__('warps', [w for w in room.get('warps', []) if w['id'] != wid]), TEXT_RED))
        self._open_context_menu(pos, items)

    def _open_super_link_menu(self, pos: tuple[int, int], lid: str) -> None:
        mdata = self._current_map()
        blocked = mdata.setdefault('blocked_links', [])
        lconds = mdata.setdefault('link_conds', {})
        def _set_open():
            if lid in blocked:
                blocked.remove(lid)
            lconds.pop(lid, None)
        def _set_blk():
            lconds.pop(lid, None)
            if lid not in blocked:
                blocked.append(lid)
        def _set_gate():
            if lid in blocked:
                blocked.remove(lid)
            lconds[lid] = {'min_p': self.link_gate_p}
        self._open_context_menu(pos, [
            ("Set Open (Always)", _set_open, TEXT_GREEN),
            (f"Set Open if P>={self.link_gate_p}", _set_gate, TEXT_GOLD),
            ("Set Always Blocked", _set_blk, TEXT_RED),
        ])

    # ------------------------------------------------------------------
    # MAIN LOOP & INPUT HANDLING
    # ------------------------------------------------------------------
    def _commit_rgb_box(self) -> None:
        if self.rgb_focus is None:
            return
        try:
            val = max(0, min(255, int(self.rgb_input)))
        except ValueError:
            self.rgb_focus = None
            return
        col = list(self.palette[self.palette_idx])
        col[self.rgb_focus] = val
        self.palette[self.palette_idx] = tuple(col)
        self.rgb_focus = None

    def _apply_micro_paint(self, px: int, py: int, erase: bool = False) -> None:
        surf = self.surfaces[self.selected_asset]
        if not (0 <= px < TILE_SIZE and 0 <= py < TILE_SIZE):
            return
        if erase or self.micro_tool == 'eraser':
            rgba = (0, 0, 0, 0)
            surf.set_at((px, py), rgba)
            if self.mirror_h:
                surf.set_at((TILE_SIZE - 1 - px, py), rgba)
        elif self.micro_tool == 'eyedropper':
            c = surf.get_at((px, py))
            if c.a > 0:
                self.palette[self.palette_idx] = (c.r, c.g, c.b)
        elif self.micro_tool == 'bucket':
            c = self.palette[self.palette_idx]
            self._flood_fill(surf, px, py, (*c, 255))
        else:
            rgba = (*self.palette[self.palette_idx], 255)
            surf.set_at((px, py), rgba)
            if self.mirror_h:
                surf.set_at((TILE_SIZE - 1 - px, py), rgba)

    def _apply_macro_paint(self, gx: int, gy: int, erase: bool = False) -> None:
        if not (0 <= gx < ROOM_COLS and 0 <= gy < ROOM_ROWS):
            return
        room = self._current_room()
        if self.macro_layer == 'tile':
            conds = room.setdefault('tile_conds', {})
            ckey = f"{gx},{gy},{self.macro_z}"
            if self.macro_z == 0:
                if erase:
                    tlist = self._tile_ids()
                    room['tiles'][gy][gx] = tlist[0] if tlist else 'stone'
                    conds.pop(ckey, None)
                else:
                    room['tiles'][gy][gx] = self.macro_tile_id
            else:
                layers = room.setdefault('layers', [])
                while len(layers) < self.macro_z:
                    layers.append([[None for _ in range(ROOM_COLS)] for _ in range(ROOM_ROWS)])
                layers[self.macro_z - 1][gy][gx] = None if erase else self.macro_tile_id
                if erase:
                    conds.pop(ckey, None)
            if not erase and self.tile_cond_mode:
                cdict = self._cond_dict_for(self.cond_op, self.cond_p)
                if cdict:
                    conds[ckey] = cdict
        elif self.macro_layer == 'trigger':
            room['triggers'] = [t for t in room.get('triggers', []) if not (t['x'] == gx and t['y'] == gy)]
            if not erase:
                tkey = TRIGGER_TYPES[self.macro_trigger_idx][0]
                tdict = {'key': tkey, 'x': gx, 'y': gy}
                cdict = self._cond_dict_for(self.trig_cond_op, self.cond_p)
                if cdict:
                    tdict.update(cdict)
                room['triggers'].append(tdict)
        elif self.macro_layer == 'warp':
            room['warps'] = [w for w in room.get('warps', []) if not (w['x'] == gx and w['y'] == gy)]
            if not erase:
                _, wlbl = WARP_STYLES[self.macro_warp_style_idx]
                wid = self._next_unique_name('w', {w['id'] for w in room['warps']})
                room['warps'].append({'id': wid, 'x': gx, 'y': gy, 'label': wlbl, 'target': None})
        else:
            events = room.setdefault('story_events', [])
            room['story_events'] = [e for e in events if not (e['x'] == gx and e['y'] == gy)]
            if not erase:
                ev = {'kind': self.story_kind, 'x': gx, 'y': gy, 'ch': self.story_ch}
                if self.story_kind in ('enemy', 'ambush'):
                    ev['wave'] = self.story_wave
                if self.story_kind == 'enemy' and self.enemy_names:
                    ev['enemy'] = self.enemy_names[self.enemy_idx % len(self.enemy_names)]
                room['story_events'].append(ev)

    def run(self) -> None:
        running = True
        while running:
            w, h = self.screen.get_size()
            mouse_pos = pg.mouse.get_pos()
            self.screen.fill(BG_DARK)

            top_actions: list[tuple[Button, callable]] = []
            pg.draw.rect(self.screen, BG_PANEL, (0, 0, w, 44))
            pg.draw.line(self.screen, BORDER, (0, 44), (w, 44), 1)
            for idx, label in enumerate(("1: Micro (Tile/Sprite)", "2: Macro (Room)", "3: Super-Macro (Overworld)")):
                bt = Button((12 + idx * 204, 7, 196, 30), label, active=(self.tab == idx))
                top_actions.append((bt, lambda i=idx: setattr(self, 'tab', i)))

            bw_1 = Button((w - 310, 7, 74, 30), "World 1", active=(self.world_num == 1))
            bw_2 = Button((w - 230, 7, 74, 30), "World 2", active=(self.world_num == 2))
            bsave = Button((w - 148, 7, 134, 30), "Save All (Ctrl+S)", bg=(42, 124, 78), hover=(54, 158, 98))
            top_actions.extend([
                (bw_1, lambda: self._switch_world(1)),
                (bw_2, lambda: self._switch_world(2)),
                (bsave, self.save_all),
            ])
            for btn, _ in top_actions:
                btn.draw(self.screen, self.font_small, mouse_pos)

            if self.tab == 0:
                tab_actions = self._draw_micro(self.screen, w, h, mouse_pos)
            elif self.tab == 1:
                tab_actions = self._draw_macro(self.screen, w, h, mouse_pos)
            else:
                tab_actions = self._draw_super(self.screen, w, h, mouse_pos)

            now = pg.time.get_ticks() / 1000.0
            if now < self.status_until:
                st = self.font_small.render(self.status_msg, True, TEXT_GREEN)
                self.screen.blit(st, (630, 15))

            self._draw_overlays(self.screen, w, h, mouse_pos)
            pg.display.flip()
            dt = min(0.05, self.clock.tick(60) / 1000.0)

            for event in pg.event.get():
                if event.type == pg.QUIT:
                    running = False
                    break
                if event.type == pg.VIDEORESIZE:
                    self.screen = pg.display.set_mode((max(980, event.w), max(640, event.h)), pg.RESIZABLE)
                    continue

                if self.context_menu:
                    if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
                        self.context_menu = None
                        continue
                    if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                        hit_fn = None
                        for rr, fn in self.context_menu.get('rects', []):
                            if rr.collidepoint(event.pos):
                                hit_fn = fn
                                break
                        self.context_menu = None
                        self._block_paint_until_release = True
                        if hit_fn:
                            hit_fn()
                        continue
                    if event.type == pg.MOUSEBUTTONDOWN and event.button == 3:
                        self.context_menu = None
                        self._block_paint_until_release = True

                if self.sort_dropdown_open and self.tab == 2:
                    if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
                        self.sort_dropdown_open = False
                        continue
                    if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                        picked = None
                        for rr, sk in self._sort_option_rects:
                            if rr.collidepoint(event.pos):
                                picked = sk
                                break
                        self._block_paint_until_release = True
                        if picked:
                            self.sort_mode = picked
                            self.super_room_scroll = 0
                            self.sort_dropdown_open = False
                            continue
                        if not self._sort_btn_rect.collidepoint(event.pos):
                            self.sort_dropdown_open = False

                if self.rgb_focus is not None and event.type == pg.KEYDOWN:
                    if event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                        self._commit_rgb_box()
                    elif event.key == pg.K_ESCAPE:
                        self.rgb_focus = None
                    elif event.key == pg.K_BACKSPACE:
                        self.rgb_input = self.rgb_input[:-1]
                    elif event.unicode.isdigit() and len(self.rgb_input) < 3:
                        self.rgb_input += event.unicode
                    continue

                if self.asset_rename_active and event.type == pg.KEYDOWN:
                    if event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                        self._commit_asset_rename()
                    elif event.key == pg.K_ESCAPE:
                        self.asset_rename_active = False
                    elif event.key == pg.K_BACKSPACE:
                        self.asset_rename_buf = self.asset_rename_buf[:-1]
                    elif event.unicode and (event.unicode.isalnum() or event.unicode in ('_', '-', ' ')):
                        self.asset_rename_buf += event.unicode
                    continue

                if self.room_rename_active and event.type == pg.KEYDOWN:
                    if event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                        self._commit_room_rename()
                    elif event.key == pg.K_ESCAPE:
                        self.room_rename_active = False
                    elif event.key == pg.K_BACKSPACE:
                        self.room_rename_buf = self.room_rename_buf[:-1]
                    elif event.unicode and (event.unicode.isalnum() or event.unicode in ('_', '-', ' ')):
                        self.room_rename_buf += event.unicode
                    continue

                if self.map_rename_active and event.type == pg.KEYDOWN:
                    if event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                        self._commit_map_rename()
                    elif event.key == pg.K_ESCAPE:
                        self.map_rename_active = False
                    elif event.key == pg.K_BACKSPACE:
                        self.map_rename_buf = self.map_rename_buf[:-1]
                    elif event.unicode and (event.unicode.isalnum() or event.unicode in ('_', '-', ' ')):
                        self.map_rename_buf += event.unicode
                    continue

                if self.cond_range_active:
                    if event.type == pg.KEYDOWN:
                        if event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                            self._commit_cond_range()
                        elif event.key == pg.K_ESCAPE:
                            self.cond_range_active = False
                            self.cond_range_target = None
                        elif event.key == pg.K_BACKSPACE:
                            self.cond_range_buf = self.cond_range_buf[:-1]
                        elif event.unicode and event.unicode in '0123456789pPalwysALWYS<>=.- ':
                            if len(self.cond_range_buf) < 28:
                                self.cond_range_buf += event.unicode
                    continue

                if self.tile_pick_target:
                    if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
                        self.tile_pick_target = None
                        self.linking_source = None
                    elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1 and self._tile_picker_rect:
                        gr, ts = self._tile_picker_rect
                        if gr.collidepoint(event.pos):
                            tx = (event.pos[0] - gr.x) // ts
                            ty = (event.pos[1] - gr.y) // ts
                            self._finalize_warp_target(tx, ty)
                    continue

                if event.type == pg.KEYDOWN:
                    if event.key == pg.K_ESCAPE and self.linking_source:
                        self.linking_source = None
                        continue
                    if event.key == pg.K_s and (event.mod & pg.KMOD_CTRL):
                        self.save_all()
                        continue
                    if event.key == pg.K_1:
                        self.tab = 0
                    elif event.key == pg.K_2:
                        self.tab = 1
                    elif event.key == pg.K_3:
                        self.tab = 2
                    elif self.tab == 0:
                        key_tools = {pg.K_b: 'pencil', pg.K_g: 'bucket', pg.K_e: 'eraser', pg.K_i: 'eyedropper'}
                        if event.key in key_tools:
                            self.micro_tool = key_tools[event.key]

                handled = False
                for btn, fn in top_actions + tab_actions:
                    if btn.clicked(event):
                        self._block_paint_until_release = True
                        fn()
                        handled = True
                        break
                if handled:
                    continue

                if self.tab == 0:
                    self._handle_micro_event(event, w, h)
                elif self.tab == 1:
                    self._handle_macro_event(event, w, h)
                else:
                    self._handle_super_event(event, w, h)

            mbtns = pg.mouse.get_pressed()
            if not mbtns[0] and not mbtns[2]:
                self._block_paint_until_release = False
            overlay_open = bool(self.context_menu or self.sort_dropdown_open or self._block_paint_until_release)
            if self.tab == 0 and mbtns[0] and not overlay_open:
                lo = self._micro_layout(w, h)
                if self.dragging_slider is not None:
                    sl = lo['sliders'][self.dragging_slider]
                    ratio = max(0.0, min(1.0, (mouse_pos[0] - sl.x) / max(1, sl.width)))
                    col = list(self.palette[self.palette_idx])
                    col[self.dragging_slider] = int(round(ratio * 255))
                    self.palette[self.palette_idx] = tuple(col)
                elif lo['canvas'].collidepoint(mouse_pos) and self.micro_tool != 'bucket':
                    px = (mouse_pos[0] - lo['canvas'].x) // lo['pix_sz']
                    py = (mouse_pos[1] - lo['canvas'].y) // lo['pix_sz']
                    self._apply_micro_paint(px, py, erase=False)
            elif self.tab == 1 and mbtns[0] and not overlay_open:
                lo = self._macro_layout(w, h)
                if lo['canvas'].collidepoint(mouse_pos):
                    gx = (mouse_pos[0] - lo['canvas'].x) // lo['tsize']
                    gy = (mouse_pos[1] - lo['canvas'].y) // lo['tsize']
                    self._apply_macro_paint(gx, gy, erase=False)
            elif self.tab == 2 and not self.tile_pick_target:
                # Super-Macro panning via middle-drag or Arrow/WASD keys
                if self._panning and self._pan_start:
                    lo = self._super_layout(w, h)
                    sx0, sy0, cx0, cy0 = self._pan_start
                    self.cam_x = cx0 - (mouse_pos[0] - sx0) / max(1, lo['cw'])
                    self.cam_y = cy0 - (mouse_pos[1] - sy0) / max(1, lo['ch'])
                if not (self.map_rename_active or self.room_rename_active or self.asset_rename_active):
                    keys = pg.key.get_pressed()
                    pan_spd = 3.5 * dt / max(0.5, self.grid_zoom)
                    if keys[pg.K_LEFT] or keys[pg.K_a]:
                        self.cam_x -= pan_spd
                    if keys[pg.K_RIGHT] or keys[pg.K_d]:
                        self.cam_x += pan_spd
                    if keys[pg.K_UP] or keys[pg.K_w]:
                        self.cam_y -= pan_spd
                    if keys[pg.K_DOWN] or keys[pg.K_s]:
                        self.cam_y += pan_spd

            if not mbtns[0]:
                self.dragging_slider = None
                if not mbtns[1]:
                    self._panning = False

        pg.quit()

    def _switch_world(self, wn: int) -> None:
        self.world_num = wn
        self.map_id = next(iter(self.worlds[wn]['maps']))
        self.current_room_id = next(iter(self._current_map()['rooms']))
        self.selected_room_for_place = self.current_room_id
        self.selected_rooms = {self.current_room_id}
        self.selected_warp_id = None
        self._sync_room_story_defaults()
        self.center_camera()

    def _handle_micro_event(self, event: pg.event.Event, w: int, h: int) -> None:
        lo = self._micro_layout(w, h)
        if event.type == pg.MOUSEWHEEL and lo['sidebar'].collidepoint(pg.mouse.get_pos()):
            max_off = max(0, len(self.tileset) - self._micro_vis)
            self.micro_scroll = max(0, min(max_off, self.micro_scroll - event.y))
            return
        if event.type == pg.MOUSEBUTTONDOWN and event.button in (1, 3):
            for i, sr in enumerate(lo['swatches']):
                if sr.collidepoint(event.pos):
                    self.palette_idx = i
                    self.rgb_focus = None
                    return
            for i, br in enumerate(lo['rgb_boxes']):
                if br.collidepoint(event.pos):
                    self.rgb_focus = i
                    self.rgb_input = str(self.palette[self.palette_idx][i])
                    return
            for i, sl in enumerate(lo['sliders']):
                if sl.inflate(8, 8).collidepoint(event.pos):
                    self.dragging_slider = i
                    return
            for rr, tid in getattr(self, '_micro_asset_rects', []):
                if rr.collidepoint(event.pos):
                    if event.button == 3:
                        self._open_micro_asset_menu(event.pos, tid)
                    else:
                        self.selected_asset = tid
                    return
            if lo['canvas'].collidepoint(event.pos):
                px = (event.pos[0] - lo['canvas'].x) // lo['pix_sz']
                py = (event.pos[1] - lo['canvas'].y) // lo['pix_sz']
                if event.button == 3:
                    self._open_micro_canvas_menu(event.pos, px, py)
                else:
                    self._apply_micro_paint(px, py, erase=False)

    def _handle_macro_event(self, event: pg.event.Event, w: int, h: int) -> None:
        lo = self._macro_layout(w, h)
        if event.type == pg.MOUSEWHEEL and lo['sb'].collidepoint(pg.mouse.get_pos()):
            if self.macro_layer == 'tile':
                total = len(self._tile_ids())
            elif self.macro_layer == 'trigger':
                total = len(TRIGGER_TYPES)
            elif self.macro_layer == 'story':
                total = len(self.enemy_names) if self.story_kind == 'enemy' else 0
            else:
                total = len(WARP_STYLES)
            max_off = max(0, total - self._macro_vis)
            self.macro_scroll = max(0, min(max_off, self.macro_scroll - event.y))
            return
        if event.type == pg.MOUSEBUTTONDOWN and event.button in (1, 3):
            for rr, val in getattr(self, '_macro_palette_rects', []):
                if rr.collidepoint(event.pos):
                    if event.button == 3 and self.macro_layer == 'tile':
                        self._open_macro_tile_menu(event.pos, val)
                        return
                    if self.macro_layer == 'tile':
                        now = pg.time.get_ticks() / 1000.0
                        if self.macro_tile_id == val and (now - self._last_tile_click[1]) < 0.38 and self._last_tile_click[0] == val:
                            self._edit_macro_tile_in_micro()
                            return
                        self.macro_tile_id = val
                        self._last_tile_click = (val, now)
                    elif self.macro_layer == 'trigger':
                        self.macro_trigger_idx = val
                    elif self.macro_layer == 'story':
                        self.enemy_idx = val
                    else:
                        self.macro_warp_style_idx = val
                    return
            if lo['canvas'].collidepoint(event.pos):
                gx = (event.pos[0] - lo['canvas'].x) // lo['tsize']
                gy = (event.pos[1] - lo['canvas'].y) // lo['tsize']
                if event.button == 3:
                    self._open_macro_cell_menu(event.pos, gx, gy)
                else:
                    self._apply_macro_paint(gx, gy, erase=False)

    def _handle_super_event(self, event: pg.event.Event, w: int, h: int) -> None:
        lo = self._super_layout(w, h)
        if event.type == pg.MOUSEWHEEL:
            mpos = pg.mouse.get_pos()
            if self._super_room_list_rect.collidepoint(mpos):
                total_rms = len(self._current_map()['rooms'])
                self.super_room_scroll = max(0, min(max(0, total_rms - self._super_room_vis), self.super_room_scroll - event.y))
                return
            if self._super_warp_list_rect.collidepoint(mpos):
                rooms = self._current_map()['rooms']
                sel_rid = self.selected_room_for_place if self.selected_room_for_place in rooms else self.current_room_id
                total_wps = len(rooms.get(sel_rid, {}).get('warps', []))
                self.super_warp_scroll = max(0, min(max(0, total_wps - self._super_warp_vis), self.super_warp_scroll - event.y))
                return
            if lo['area'].collidepoint(mpos):
                self.grid_zoom = max(0.55, min(1.6, round(self.grid_zoom + event.y * 0.1, 2)))
                return
        if event.type == pg.MOUSEBUTTONUP and event.button in (1, 2):
            self._panning = False
        if event.type != pg.MOUSEBUTTONDOWN:
            return

        if event.button == 2 or (event.button == 1 and (pg.key.get_mods() & pg.KMOD_SHIFT)):
            if lo['area'].collidepoint(event.pos):
                self._panning = True
                self._pan_start = (event.pos[0], event.pos[1], self.cam_x, self.cam_y)
                return

        mdata = self._current_map()
        rooms = mdata['rooms']
        if event.button == 1:
            for wr, wid in getattr(self, '_super_warp_rects', []):
                if wr.collidepoint(event.pos):
                    self.selected_warp_id = wid
                    return
            for lr, lid in getattr(self, '_super_links', []):
                if lr.collidepoint(event.pos):
                    blocked = mdata.setdefault('blocked_links', [])
                    lconds = mdata.setdefault('link_conds', {})
                    if self.link_gate_mode:
                        if lid in blocked:
                            blocked.remove(lid)
                        if lconds.get(lid, {}).get('min_p') == self.link_gate_p:
                            lconds.pop(lid, None)
                        else:
                            lconds[lid] = {'min_p': self.link_gate_p}
                    else:
                        lconds.pop(lid, None)
                        if lid in blocked:
                            blocked.remove(lid)
                        else:
                            blocked.append(lid)
                    return
            ctrl_held = bool(pg.key.get_mods() & pg.KMOD_CTRL)
            for rr, rid in getattr(self, '_super_room_rects', []):
                if rr.collidepoint(event.pos):
                    self.selected_room_for_place = rid
                    if ctrl_held:
                        self.selected_rooms.symmetric_difference_update({rid})
                    else:
                        self.selected_rooms = {rid}
                    self.selected_warp_id = None
                    if self.linking_source:
                        self.tile_pick_target = (self.world_num, self.map_id, rid)
                    return
            for cr, gx, gy, occupant in getattr(self, '_super_cells', []):
                if cr.collidepoint(event.pos):
                    if self.linking_source:
                        if occupant:
                            self.tile_pick_target = (self.world_num, self.map_id, occupant)
                        return
                    if ctrl_held and occupant:
                        self.selected_room_for_place = occupant
                        self.selected_rooms.symmetric_difference_update({occupant})
                        self.selected_warp_id = None
                        return
                    sel = self.selected_room_for_place
                    if sel and sel in rooms:
                        if occupant == sel:
                            now = pg.time.get_ticks() / 1000.0
                            if self._last_grid_click[0] == sel and (now - self._last_grid_click[1]) < 0.4:
                                self._edit_selected_in_macro()
                            self._last_grid_click = (sel, now)
                        elif occupant is not None:
                            rooms[occupant]['grid_pos'] = rooms[sel].get('grid_pos')
                            rooms[sel]['grid_pos'] = [gx, gy]
                        else:
                            rooms[sel]['grid_pos'] = [gx, gy]
                    elif occupant:
                        self.selected_room_for_place = occupant
                        self.selected_rooms = {occupant}
                        self.selected_warp_id = None
                    return
        elif event.button == 3:
            sel_rid = self.selected_room_for_place if self.selected_room_for_place in rooms else self.current_room_id
            for wr, wid in getattr(self, '_super_warp_rects', []):
                if wr.collidepoint(event.pos):
                    self._open_super_warp_menu(event.pos, sel_rid, wid)
                    return
            for lr, lid in getattr(self, '_super_links', []):
                if lr.collidepoint(event.pos):
                    self._open_super_link_menu(event.pos, lid)
                    return
            for rr, rid in getattr(self, '_super_room_rects', []):
                if rr.collidepoint(event.pos):
                    self._open_super_room_menu(event.pos, rid)
                    return
            for cr, gx, gy, occupant in getattr(self, '_super_cells', []):
                if cr.collidepoint(event.pos) and occupant:
                    self._open_super_room_menu(event.pos, occupant)
                    return


if __name__ == '__main__':
    MapEditor().run()
