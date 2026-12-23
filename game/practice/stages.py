import json
import os
import time
import pygame as pg
from game_ui import (
    BG_STAGE, BORDER_STAGE, BAR_TRACK, TEXT_CYAN, TEXT_GOLD, TEXT_GREEN,
    TEXT_MAGENTA, TEXT_MAIN, TEXT_MUTED, _load_ui_font, get_ui, health_color,
)


ASSETS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'assets'))
VIRT_COLS = 24
VIRT_ROWS = 11
VIRT_TILE = 16
VIRT_W = VIRT_COLS * VIRT_TILE  # 384
VIRT_H = VIRT_ROWS * VIRT_TILE  # 176

TRIGGER_STYLE = {
    'story': ('Story', (232, 184, 56)),
    'battle': ('Battle', (220, 62, 70)),
    'hospital': ('Hospital', (72, 196, 120)),
    'market': ('Market', (238, 142, 46)),
    'gym': ('Training Gym', (82, 142, 236)),
    'alchemy': ('Alchemy', (176, 104, 236)),
    'save': ('Save / Load', (66, 206, 226)),
    'map': ('Town Map', (242, 118, 192)),
    'quit': ('Quit', (148, 158, 176)),
}


_MAP_SENTINEL = object()


class _BonusEncounterAction:
    """World action wrapper for fighting an optional leftover bonus monster on the map."""

    def __init__(self, hub: 'HubMap', enc: dict):
        self.hub = hub
        self.enc = enc
        self.name = enc.get('enemy') or 'Bonus Encounter'

    def run(self, player=None, world=None, xp_thresholds=None):
        import copy as _copy
        from battle import Battle
        from monsters import init_enemies

        bat = Battle(player, xp_thresholds)
        all_mons = init_enemies()
        mons = []
        for mname in self.enc.get('monster_names', []):
            tmpl = next((m for m in all_mons if m.name.lower() == mname.lower()), None)
            if tmpl is not None:
                mons.append(_copy.deepcopy(tmpl))
        if not mons:
            self.hub._remove_bonus_encounter(self.enc['eid'], player)
            return True

        bat._in_map_encounter = True
        try:
            alive = bat.battle(
                mons,
                dialog=None,
                collective=bool(self.enc.get('collective', False)),
                surprise=bool(self.enc.get('surprise', False)),
                boss_dialog=None,
            )
        finally:
            bat._in_map_encounter = False
        if not alive:
            return False
        if getattr(bat, 'last_outcome', 'victory') == 'ran':
            self.hub._enc_latch = self.enc['eid']
            return True
        self.hub._remove_bonus_encounter(self.enc['eid'], player)
        self.hub._enc_latch = None
        return True


def _action_key(option) -> str:
    """Map a world_options entry to a stable hub pad key."""
    cls_name = type(option).__name__.lower()
    if hasattr(option, 'play_story') or cls_name.startswith('book'):
        return 'story'
    mapping = {
        'battle': 'battle',
        'hospital': 'hospital',
        'marketplace': 'market',
        'gym': 'gym',
        'alchemy': 'alchemy',
        'saveload': 'save',
        'quit': 'quit',
    }
    return mapping.get(cls_name, getattr(option, 'name', cls_name).lower())


class BattleStage:
    """Zelda/RPG split battle view: party bars on left, enemies on right."""

    def __init__(self, battle_obj, is_boss: bool = False):
        self.battle = battle_obj
        self.is_boss = is_boss
        self.title_font = _load_ui_font(17, bold=True)
        self.name_font = _load_ui_font(14, bold=True)
        self.stat_font = _load_ui_font(12, bold=True)

    def _draw_unit_card(self, screen: pg.Surface, rect: pg.Rect, unit,
                        is_enemy: bool = False, downed: bool = False) -> None:
        bg = (30, 34, 46) if downed else ((44, 28, 36) if is_enemy else (26, 38, 52))
        border = (78, 54, 68) if is_enemy else (64, 92, 128)
        if downed:
            border = (54, 58, 70)
        pg.draw.rect(screen, bg, rect, border_radius=6)
        pg.draw.rect(screen, border, rect, width=1, border_radius=6)

        title = getattr(unit, 'title', '')
        label = f"{unit.name} ({title})" if (is_enemy and title) else str(unit.name)
        if getattr(unit, 'has_phases', False) and getattr(unit, 'phases', 0) > 0:
            label += f" [P{unit.phases}]"
        lv = getattr(unit, 'level', None)
        lv_str = f"Lv {lv}" if lv is not None else ""

        name_col = TEXT_MUTED if downed else (TEXT_GOLD if is_enemy and title else TEXT_MAIN)
        name_s = self.name_font.render(label, True, name_col)
        screen.blit(name_s, (rect.x + 10, rect.y + 6))
        if lv_str:
            lv_s = self.stat_font.render(lv_str, True, TEXT_MUTED)
            screen.blit(lv_s, (rect.right - lv_s.get_width() - 10, rect.y + 8))

        # Labeled HP bar
        maxhp = max(1, getattr(unit, 'maxhp', getattr(unit, 'hp', 1)))
        hp = max(0, getattr(unit, 'hp', 0))
        pct = (hp / maxhp) * 100.0
        has_mag = (not is_enemy) and hasattr(unit, 'maxmag') and hasattr(unit, 'mag')
        bar_h = 14 if has_mag else 18
        bar_y = rect.y + 26
        bar_rect = pg.Rect(rect.x + 10, bar_y, rect.width - 20, bar_h)

        pg.draw.rect(screen, BAR_TRACK, bar_rect, border_radius=4)
        fill_w = int(bar_rect.width * min(1.0, hp / maxhp))
        if fill_w > 0:
            pg.draw.rect(screen, health_color(pct),
                         (bar_rect.x, bar_rect.y, fill_w, bar_rect.height), border_radius=4)
        pg.draw.rect(screen, border, bar_rect, width=1, border_radius=4)

        hp_txt = self.stat_font.render(f"HP {hp}/{maxhp}", True, TEXT_MAIN)
        screen.blit(hp_txt, (bar_rect.x + (bar_rect.width - hp_txt.get_width()) // 2,
                             bar_rect.y + (bar_rect.height - hp_txt.get_height()) // 2))

        if has_mag:
            mag = max(0, unit.mag)
            maxmag = max(1, unit.maxmag)
            mp_rect = pg.Rect(rect.x + 10, bar_y + bar_h + 4, rect.width - 20, 12)
            pg.draw.rect(screen, BAR_TRACK, mp_rect, border_radius=3)
            mp_w = int(mp_rect.width * min(1.0, mag / maxmag))
            if mp_w > 0:
                pg.draw.rect(screen, TEXT_MAGENTA, (mp_rect.x, mp_rect.y, mp_w, mp_rect.height), border_radius=3)
            mp_txt = self.stat_font.render(f"MP {mag}/{maxmag}", True, TEXT_MAIN)
            screen.blit(mp_txt, (mp_rect.x + (mp_rect.width - mp_txt.get_width()) // 2,
                                 mp_rect.y + (mp_rect.height - mp_txt.get_height()) // 2))

    def draw(self, screen: pg.Surface, vp: pg.Rect) -> None:
        arena_bg = (30, 20, 28) if self.is_boss else (20, 28, 36)
        pg.draw.rect(screen, arena_bg, vp, border_radius=8)

        # Header banner
        hdr_text = "BOSS ENCOUNTER" if self.is_boss else "BATTLE STAGE"
        hdr_col = TEXT_GOLD if self.is_boss else TEXT_CYAN
        hdr_s = self.title_font.render(hdr_text, True, hdr_col)
        screen.blit(hdr_s, (vp.centerx - hdr_s.get_width() // 2, vp.y + 10))

        auto_on = getattr(self.battle.active_player, 'auto_battle', False)
        auto_s = self.stat_font.render(f"Auto-Battle: {'ON' if auto_on else 'OFF'}", True,
                                       TEXT_GREEN if auto_on else TEXT_MUTED)
        screen.blit(auto_s, (vp.right - auto_s.get_width() - 16, vp.y + 14))

        # Column geometry
        pad = 18
        col_w = max(210, min(360, (vp.width - (pad * 4)) // 2))
        left_x = vp.x + pad
        right_x = vp.right - pad - col_w
        top_y = vp.y + 42

        # Left column: Party (active player + allies)
        party_hdr = self.stat_font.render("PARTY", True, TEXT_CYAN)
        screen.blit(party_hdr, (left_x, top_y))

        allies = [self.battle.active_player] + list(getattr(self.battle.active_player, 'allies', []))
        seen_ids = set()
        party_units = []
        for u in allies:
            if id(u) not in seen_ids:
                seen_ids.add(id(u))
                party_units.append(u)

        avail_h = max(120, vp.bottom - top_y - 28)
        row_gap = 8
        card_h = min(64, max(44, (avail_h - row_gap * max(0, len(party_units) - 1)) // max(1, len(party_units))))
        for idx, unit in enumerate(party_units):
            cy = top_y + 20 + idx * (card_h + row_gap)
            if cy + card_h > vp.bottom - 8:
                break
            downed = (unit not in self.battle.active_teamates) or (getattr(unit, 'hp', 0) <= 0)
            self._draw_unit_card(screen, pg.Rect(left_x, cy, col_w, card_h),
                                 unit, is_enemy=False, downed=downed)

        # Right column: Active enemies
        enemy_hdr = self.stat_font.render("ENEMIES", True, TEXT_GOLD)
        screen.blit(enemy_hdr, (right_x, top_y))

        enemies = list(self.battle.active_monsters)
        e_card_h = min(62, max(42, (avail_h - row_gap * max(0, len(enemies) - 1)) // max(1, len(enemies))))
        for idx, mon in enumerate(enemies):
            cy = top_y + 20 + idx * (e_card_h + row_gap)
            if cy + e_card_h > vp.bottom - 8:
                break
            self._draw_unit_card(screen, pg.Rect(right_x, cy, col_w, e_card_h),
                                 mon, is_enemy=True, downed=(getattr(mon, 'hp', 0) <= 0))

        # Subtle center divider
        vs_s = self.title_font.render("VS", True, TEXT_MUTED)
        screen.blit(vs_s, (vp.centerx - vs_s.get_width() // 2, vp.centery - vs_s.get_height() // 2))


class HubMap:
    """Walkable 2-room Zelda-style hub with sliding room transitions and pad triggers."""

    ROOMS = {
        'town': {
            'title': 'Greentown Square',
            'bg': (26, 33, 46),
            'grid': (34, 43, 60),
            'wall': (52, 66, 92),
            'east': 'wilds',
            'west': None,
            'pads': [
                {'key': 'story', 'label': 'Story Gate', 'pos': (0.50, 0.14), 'color': (232, 184, 56)},
                {'key': 'hospital', 'label': 'Hospital', 'pos': (0.18, 0.30), 'color': (72, 196, 120)},
                {'key': 'market', 'label': 'Market', 'pos': (0.18, 0.72), 'color': (238, 142, 46)},
                {'key': 'map', 'label': 'Town Map', 'pos': (0.68, 0.50), 'color': (242, 118, 192)},
                {'key': 'save', 'label': 'Save / Load', 'pos': (0.50, 0.84), 'color': (66, 206, 226)},
                {'key': 'quit', 'label': 'Quit', 'pos': (0.82, 0.84), 'color': (148, 158, 176)},
            ],
        },
        'wilds': {
            'title': 'Outskirts & Training Grounds',
            'bg': (20, 38, 30),
            'grid': (28, 52, 42),
            'wall': (46, 84, 66),
            'east': None,
            'west': 'town',
            'pads': [
                {'key': 'battle', 'label': 'Battle Arena', 'pos': (0.54, 0.48), 'color': (220, 62, 70)},
                {'key': 'gym', 'label': 'Training Gym', 'pos': (0.80, 0.22), 'color': (82, 142, 236)},
                {'key': 'alchemy', 'label': 'Alchemy Hut', 'pos': (0.80, 0.78), 'color': (176, 104, 236)},
                {'key': 'story', 'label': 'Story Path', 'pos': (0.24, 0.16), 'color': (232, 184, 56)},
            ],
        },
    }

    def __init__(self, assets_dir: str | None = ASSETS_DIR):
        self.room = 'town'
        self.px = 0.50
        self.py = 0.50
        self.facing = (0, 1)
        self.title_font = _load_ui_font(16, bold=True)
        self.pad_font = _load_ui_font(13, bold=True)
        self.hint_font = _load_ui_font(12, bold=False)
        self._last_pad_key: str | None = None
        self._door_rects: list[tuple] = []
        self._active_pad_rects: list[tuple[pg.Rect, str]] = []
        self._warp_rects: list[tuple[pg.Rect, dict]] = []
        self._warp_latch: tuple[int, str, str, int, int] | None = None
        self._visited_rooms: dict[int, set[str]] = {}
        self._bonus_encounters: dict[int, list[dict]] = {}
        self._bonus_pc_id: int | None = None
        self._enc_latch: str | None = None
        self._last_pc_id: int | None = None
        self._spawn_pc_id: int | None = None
        self._active_enc_rects: list[tuple[pg.Rect, dict]] = []
        self.assets_dir = assets_dir
        self._world_bundles: dict[int, dict] = {}
        self._custom_world: dict | None = None
        self._tileset: dict[str, dict] = {}
        self._tile_surfs: dict[str, pg.Surface] = {}
        self._last_world_num: int | None = None
        self.map_world_num: int = 1
        self.map_id: str = 'overworld'

    def _sync_visited(self, world_num: int, world_obj=None) -> set[str]:
        """Synchronize visited overworld rooms with the active player save."""
        pc = getattr(world_obj, 'pc', None)
        if pc is not None:
            pc_vis = getattr(pc, 'visited_rooms', None)
            if not isinstance(pc_vis, dict):
                pc_vis = {}
                pc.visited_rooms = pc_vis
            if id(pc) != self._last_pc_id:
                self._visited_rooms[world_num] = set(pc_vis.get(world_num, ()))
                self._last_pc_id = id(pc)
            else:
                merged = self._visited_rooms.setdefault(world_num, set())
                merged.update(pc_vis.get(world_num, ()))
                pc_vis[world_num] = set(merged)
        return self._visited_rooms.setdefault(world_num, set())

    def _sync_bonus(self, world_num: int, world_obj=None) -> list[dict]:
        """Synchronize undefeated optional bonus monsters with the active player save."""
        pc = getattr(world_obj, 'pc', None)
        if pc is not None:
            pc_b = getattr(pc, 'bonus_encounters', None)
            if not isinstance(pc_b, list):
                pc_b = []
                pc.bonus_encounters = pc_b
            if id(pc) != self._bonus_pc_id:
                self._bonus_encounters[world_num] = [dict(e) for e in pc_b if e.get('world', world_num) == world_num]
                self._bonus_pc_id = id(pc)
            else:
                # Keep player's saved list mirroring hub list for this world
                others = [e for e in pc_b if e.get('world', world_num) != world_num]
                pc.bonus_encounters = others + [dict(e) for e in self._bonus_encounters.get(world_num, [])]
        return self._bonus_encounters.setdefault(world_num, [])

    def _add_bonus_encounters(self, world_num: int, encs: list[dict], player=None) -> None:
        blist = self._bonus_encounters.setdefault(world_num, [])
        existing = {e['eid'] for e in blist}
        for enc in encs:
            if enc['eid'] in existing:
                continue
            entry = {
                'eid': enc['eid'],
                'world': world_num,
                'map': enc['map'],
                'room': enc['room'],
                'x': int(enc['x']),
                'y': int(enc['y']),
                'kind': enc['kind'],
                'enemy': enc.get('enemy', ''),
                'monster_names': [m.name for m in enc.get('monsters', [])],
                'collective': bool(enc.get('collective', False)),
                'surprise': bool(enc.get('surprise', False)),
                'is_bonus': True,
            }
            blist.append(entry)
            existing.add(enc['eid'])
        if player is not None:
            pc_b = getattr(player, 'bonus_encounters', None)
            if not isinstance(pc_b, list):
                pc_b = []
            others = [e for e in pc_b if e.get('world', world_num) != world_num]
            player.bonus_encounters = others + [dict(e) for e in blist]

    def _remove_bonus_encounter(self, eid: str, player=None) -> None:
        for wn, blist in self._bonus_encounters.items():
            self._bonus_encounters[wn] = [e for e in blist if e['eid'] != eid]
        if player is not None and isinstance(getattr(player, 'bonus_encounters', None), list):
            player.bonus_encounters = [e for e in player.bonus_encounters if e.get('eid') != eid]

    def _mark_visited(self, world_num: int, map_id: str, room_id: str, world_obj=None) -> None:
        """Record an overworld room as visited; ignore dungeons and submaps."""
        if map_id != 'overworld' or not room_id:
            return
        vis = self._visited_rooms.setdefault(world_num, set())
        vis.add(room_id)
        pc = getattr(world_obj, 'pc', None)
        if pc is not None:
            pc_vis = getattr(pc, 'visited_rooms', None)
            if not isinstance(pc_vis, dict):
                pc_vis = {}
                pc.visited_rooms = pc_vis
            pc_vis.setdefault(world_num, set()).add(room_id)

    @staticmethod
    def _normalize_world_bundle(wdata: dict, world_num: int) -> dict:
        if 'maps' in wdata:
            return wdata
        rooms = wdata.get('rooms', {})
        return {
            'version': 2,
            'world': world_num,
            'start_map': 'overworld',
            'maps': {
                'overworld': {
                    'title': 'Overworld',
                    'start_room': wdata.get('start_room', next(iter(rooms), 'town')),
                    'blocked_links': wdata.get('blocked_links', []),
                    'rooms': rooms,
                },
            },
        }

    def _load_bundle(self, world_num: int) -> dict | None:
        if not self.assets_dir:
            return None
        map_path = os.path.join(self.assets_dir, 'maps', f'world_{world_num}.json')
        if not os.path.exists(map_path):
            return None
        with open(map_path, 'r', encoding='utf-8') as f:
            bundle = self._normalize_world_bundle(json.load(f), world_num)
        self._world_bundles[world_num] = bundle
        return bundle

    @staticmethod
    def _cond_met(cond: dict | None, progress: int | None) -> bool:
        """Check whether an optional min_p / max_p progression condition is satisfied."""
        if not cond or progress is None:
            return True
        min_p = cond.get('min_p')
        max_p = cond.get('max_p')
        if min_p is not None and progress < min_p:
            return False
        if max_p is not None and progress > max_p:
            return False
        return True

    def _find_progress_spawn(self, bundle: dict, progress: int | None) -> tuple[str, str, int, int] | None:
        """Locate a Chapter Spawn marker matching `progress` in world bundle maps."""
        if progress is None or not bundle:
            return None
        maps = bundle.get('maps', {})
        start_m = bundle.get('start_map', 'overworld')
        order = ([start_m] if start_m in maps else []) + [m for m in maps if m != start_m]
        for mid in order:
            for rid, rdata in maps[mid].get('rooms', {}).items():
                for ev in rdata.get('story_events', []):
                    if ev.get('kind') == 'spawn' and ev.get('ch') == progress:
                        return mid, rid, int(ev.get('x', VIRT_COLS // 2)), int(ev.get('y', VIRT_ROWS // 2))
        return None

    def _find_enemy_surf(self, enemy_name: str) -> pg.Surface | None:
        """Find a custom sprite surface matching an enemy name, if drawn in tileset."""
        target = enemy_name.strip().lower().replace(' ', '_')
        for tid, surf in self._tile_surfs.items():
            if tid.lower().replace(' ', '_') == target:
                return surf
        return None

    @staticmethod
    def _save_pc_map_state(pc, world_num: int, map_id: str, room_id: str, px: float, py: float) -> None:
        if pc is not None:
            pc.map_state = {
                'world': world_num,
                'map': map_id,
                'room': room_id,
                'px': float(px),
                'py': float(py),
            }

    def _on_save_trigger(self, room: dict, px: float, py: float, progress: int | None) -> tuple[int, int] | None:
        """Return (tx, ty) of an active 'save' trigger overlapped by (px, py), or None."""
        cx, cy = px * VIRT_W, py * VIRT_H
        pr = pg.Rect(cx - 7, cy - 7, 14, 14)
        for trig in room.get('triggers', []):
            if trig.get('key') != 'save' or not self._cond_met(trig, progress):
                continue
            tx, ty = int(trig['x']), int(trig['y'])
            tr = pg.Rect(tx * VIRT_TILE, ty * VIRT_TILE, VIRT_TILE, VIRT_TILE)
            if pr.colliderect(tr):
                return tx, ty
        return None

    def _find_save_safe_spawn(self, mdata: dict, room_id: str, save_tx: int, save_ty: int,
                              progress: int | None) -> tuple[str, float, float]:
        """Resolve a safe load position away from a save dot: map spawn marker first, else adjacent tile."""
        rooms = mdata.get('rooms', {})
        # 1. Prefer a designated spawn marker matching progress on this map, or any spawn in this room
        ranked = []
        for rid, rdata in rooms.items():
            for ev in rdata.get('story_events', []):
                if ev.get('kind') != 'spawn':
                    continue
                ch_match = (progress is not None and ev.get('ch') == progress)
                same_rm = (rid == room_id)
                if not ch_match and not same_rm:
                    continue
                rank = (0 if (ch_match and same_rm) else (1 if ch_match else 2))
                ranked.append((rank, rid, int(ev.get('x', VIRT_COLS // 2)), int(ev.get('y', VIRT_ROWS // 2))))
        if ranked:
            ranked.sort(key=lambda t: t[0])
            _, s_room, sx, sy = ranked[0]
            px, py = self._find_safe_spawn(sx, sy, s_room, progress=progress)
            return s_room, px, py

        # 2. Fall back to an unoccupied walkable tile adjacent to the save dot tile
        room = rooms[room_id]
        occupied = {
            (int(t['x']), int(t['y']))
            for t in room.get('triggers', [])
            if self._cond_met(t, progress)
        }
        occupied.update((int(w['x']), int(w['y'])) for w in room.get('warps', []))
        occupied.add((save_tx, save_ty))

        candidates = [
            (save_tx + 1, save_ty), (save_tx - 1, save_ty),
            (save_tx, save_ty + 1), (save_tx, save_ty - 1),
            (save_tx + 1, save_ty + 1), (save_tx - 1, save_ty + 1),
            (save_tx + 1, save_ty - 1), (save_tx - 1, save_ty - 1),
        ]
        rest = sorted(
            ((x, y) for y in range(1, VIRT_ROWS - 1) for x in range(1, VIRT_COLS - 1)),
            key=lambda p: abs(p[0] - save_tx) + abs(p[1] - save_ty),
        )
        candidates.extend(rest)
        for cx, cy in candidates:
            if not (1 <= cx <= VIRT_COLS - 2 and 1 <= cy <= VIRT_ROWS - 2):
                continue
            if (cx, cy) in occupied:
                continue
            px = (cx + 0.5) / VIRT_COLS
            py = (cy + 0.5) / VIRT_ROWS
            if not self._collides_solid(px, py, room_id, progress=progress) and self._on_save_trigger(room, px, py, progress) is None:
                return room_id, px, py

        px, py = self._find_safe_spawn(save_tx, save_ty, room_id, progress=progress)
        return room_id, px, py

    def _load_custom_world(self, world_num: int, world_obj=None) -> bool:
        """Load custom map/tileset assets created by map_editor.py if present."""
        if not self.assets_dir:
            self._custom_world = None
            return False
        tset_path = os.path.join(self.assets_dir, 'tileset.json')
        if not os.path.exists(tset_path):
            self._custom_world = None
            return False
        bundle = self._load_bundle(world_num)
        if not bundle:
            self._custom_world = None
            return False

        with open(tset_path, 'r', encoding='utf-8') as f:
            tset_data = json.load(f)
        self._tileset = tset_data.get('assets', {})
        self._tile_surfs.clear()
        for tid, meta in self._tileset.items():
            fpath = os.path.join(self.assets_dir, meta.get('file', ''))
            if os.path.exists(fpath):
                surf = pg.image.load(fpath)
                if pg.display.get_surface() is not None:
                    surf = surf.convert_alpha()
                self._tile_surfs[tid] = surf

        pc = getattr(world_obj, 'pc', None)
        progress = getattr(pc, 'progress', None) if pc is not None else None
        saved_state = getattr(pc, 'map_state', None) if pc is not None else None
        new_pc = (pc is not None and id(pc) != self._spawn_pc_id)
        need_safe_init = (self._last_world_num != world_num) or (new_pc and bool(saved_state))

        spawn_tx, spawn_ty = VIRT_COLS // 2, VIRT_ROWS // 2
        restored_exact = False
        if need_safe_init:
            self.map_world_num = world_num
            maps = bundle['maps']
            if (
                isinstance(saved_state, dict)
                and saved_state.get('world') == world_num
                and saved_state.get('map') in maps
                and saved_state.get('room') in maps[saved_state['map']].get('rooms', {})
            ):
                self.map_id = saved_state['map']
                self.room = saved_state['room']
                mdata = maps[self.map_id]
                raw_px = float(saved_state.get('px', 0.5))
                raw_py = float(saved_state.get('py', 0.5))
                self._custom_world = mdata
                save_hit = self._on_save_trigger(mdata['rooms'][self.room], raw_px, raw_py, progress)
                if save_hit is not None:
                    self.room, self.px, self.py = self._find_save_safe_spawn(
                        mdata, self.room, save_hit[0], save_hit[1], progress,
                    )
                    restored_exact = True
                    if self._on_save_trigger(mdata['rooms'][self.room], self.px, self.py, progress) is not None:
                        self._last_pad_key = 'save'
                elif not self._collides_solid(raw_px, raw_py, self.room, progress=progress):
                    self.px, self.py = raw_px, raw_py
                    restored_exact = True
                else:
                    spawn_tx = max(1, min(VIRT_COLS - 2, int(raw_px * VIRT_COLS)))
                    spawn_ty = max(1, min(VIRT_ROWS - 2, int(raw_py * VIRT_ROWS)))
            else:
                ch_spawn = self._find_progress_spawn(bundle, progress)
                if ch_spawn:
                    self.map_id, self.room, spawn_tx, spawn_ty = ch_spawn
                    mdata = maps[self.map_id]
                else:
                    self.map_id = bundle.get('start_map', next(iter(maps)))
                    mdata = maps[self.map_id]
                    rooms = mdata.get('rooms', {})
                    if not rooms:
                        self._custom_world = None
                        return False
                    self.room = mdata.get('start_room', next(iter(rooms)))
            self._last_world_num = world_num
        else:
            active_bundle = self._load_bundle(self.map_world_num) or bundle
            if self.map_id not in active_bundle['maps']:
                self.map_id = active_bundle.get('start_map', next(iter(active_bundle['maps'])))
            mdata = active_bundle['maps'][self.map_id]
            rooms = mdata.get('rooms', {})
            if not rooms:
                self._custom_world = None
                return False
            if self.room not in rooms:
                self.room = mdata.get('start_room', next(iter(rooms)))

        if pc is not None:
            self._spawn_pc_id = id(pc)
        self._custom_world = mdata
        if need_safe_init and not restored_exact:
            self.px, self.py = self._find_safe_spawn(spawn_tx, spawn_ty, self.room, progress=progress)
        self._mark_visited(self.map_world_num, self.map_id, self.room, world_obj)
        return True

    def _custom_neighbors(self, room_id: str, progress: int | None = None) -> dict[str, str]:
        """Return open {'east'|'west'|'north'|'south': target_room_id} respecting blocked and progress links."""
        if not self._custom_world:
            return {}
        rooms = self._custom_world['rooms']
        gp = rooms.get(room_id, {}).get('grid_pos')
        if not gp:
            return {}
        gx, gy = gp[0], gp[1]
        by_pos = {
            (r['grid_pos'][0], r['grid_pos'][1]): rid
            for rid, r in rooms.items() if r.get('grid_pos')
        }
        blocked = set(self._custom_world.get('blocked_links', []))
        link_conds = self._custom_world.get('link_conds', {})
        dirs = {'east': (1, 0), 'west': (-1, 0), 'south': (0, 1), 'north': (0, -1)}
        out = {}
        for dname, (dx, dy) in dirs.items():
            nb = by_pos.get((gx + dx, gy + dy))
            if nb:
                lid = '|'.join(sorted((room_id, nb)))
                if lid not in blocked and self._cond_met(link_conds.get(lid), progress):
                    out[dname] = nb
        return out

    def _tile_stack(self, room: dict, tx: int, ty: int, progress: int | None = None) -> list[str]:
        """Return ordered bottom-to-top tile IDs at (tx, ty) across Z-layers passing manual conditions."""
        conds = room.get('tile_conds', {})
        stack = []
        base_tid = room['tiles'][ty][tx]
        if base_tid and self._cond_met(conds.get(f"{tx},{ty},0"), progress):
            stack.append(base_tid)
        for z_idx, layer in enumerate(room.get('layers', []), start=1):
            if 0 <= ty < len(layer) and 0 <= tx < len(layer[ty]):
                tid = layer[ty][tx]
                if tid and self._cond_met(conds.get(f"{tx},{ty},{z_idx}"), progress):
                    stack.append(tid)
        return stack

    def _is_solid_virtual(self, vx: float, vy: float, room_id: str, progress: int | None = None) -> bool:
        """Check whether a virtual pixel coordinate lands on a solid tile."""
        if not self._custom_world:
            return False
        room = self._custom_world['rooms'][room_id]
        tx = max(0, min(VIRT_COLS - 1, int(vx // VIRT_TILE)))
        ty = max(0, min(VIRT_ROWS - 1, int(vy // VIRT_TILE)))
        stack = self._tile_stack(room, tx, ty, progress=progress)
        if not stack:
            return False
        top_tid = stack[-1]
        return bool(self._tileset.get(top_tid, {}).get('solid', False))

    def _collides_solid(self, px: float, py: float, room_id: str, progress: int | None = None) -> bool:
        cx = px * VIRT_W
        cy = py * VIRT_H
        r = 7
        return any(
            self._is_solid_virtual(x, y, room_id, progress=progress)
            for x in (cx - r, cx + r) for y in (cy - r, cy + r)
        )

    def _find_safe_spawn(self, tx: int, ty: int, room_id: str,
                         prefer_axis: str | None = None,
                         progress: int | None = None) -> tuple[float, float]:
        """Place player squarely on a tile with zero solid collision (2nd-layer safe)."""
        tx = max(1, min(VIRT_COLS - 2, tx))
        ty = max(1, min(VIRT_ROWS - 2, ty))
        candidates = [(tx, ty)]
        if prefer_axis == 'col':
            for d in range(1, VIRT_ROWS):
                for ny in (ty - d, ty + d):
                    if 1 <= ny <= VIRT_ROWS - 2:
                        candidates.append((tx, ny))
        elif prefer_axis == 'row':
            for d in range(1, VIRT_COLS):
                for nx in (tx - d, tx + d):
                    if 1 <= nx <= VIRT_COLS - 2:
                        candidates.append((nx, ty))
        # General fallback spiral within interior (excluding outer border layer)
        rest = sorted(
            ((x, y) for y in range(1, VIRT_ROWS - 1) for x in range(1, VIRT_COLS - 1)),
            key=lambda p: abs(p[0] - tx) + abs(p[1] - ty),
        )
        candidates.extend(rest)
        for cx, cy in candidates:
            px = (cx + 0.5) / VIRT_COLS
            py = (cy + 0.5) / VIRT_ROWS
            if not self._collides_solid(px, py, room_id, progress=progress):
                return px, py
        return (tx + 0.5) / VIRT_COLS, (ty + 0.5) / VIRT_ROWS

    @staticmethod
    def _draw_trigger_dot(screen: pg.Surface, rect: pg.Rect, col: tuple,
                          is_hover: bool = False, min_r: int = 5, max_r: int = 8) -> None:
        """Draw a crisp unlabeled colored dot inside a tile/pad rect."""
        r = max(min_r, min(max_r, min(rect.width, rect.height) // 4))
        cx, cy = rect.center
        if is_hover:
            pg.draw.circle(screen, TEXT_GOLD, (cx, cy), r + 3, width=2)
        pg.draw.circle(screen, (14, 18, 26), (cx, cy), r + 1)
        pg.draw.circle(screen, col, (cx, cy), r)

    def _render_custom_room(self, screen: pg.Surface, vp: pg.Rect, room_id: str,
                            option_map: dict, hover_key: str | None = None,
                            draw_player: bool = True,
                            record_interactive: bool = True,
                            progress: int | None = None,
                            encounters: list[dict] | None = None) -> list[tuple[pg.Rect, str]]:
        ui = get_ui()
        room = self._custom_world['rooms'][room_id]
        vsurf = pg.Surface((VIRT_W, VIRT_H))
        vsurf.fill((20, 24, 34))

        for ty in range(VIRT_ROWS):
            for tx in range(VIRT_COLS):
                for tid in self._tile_stack(room, tx, ty, progress=progress):
                    tsurf = self._tile_surfs.get(tid)
                    if tsurf:
                        vsurf.blit(tsurf, (tx * VIRT_TILE, ty * VIRT_TILE))

        neighbors = self._custom_neighbors(room_id, progress=progress)

        # Collect active accessible triggers (drawn as unlabeled colored dots over scaled tiles)
        active_trigs = []
        for trig in room.get('triggers', []):
            key = trig['key']
            if key not in option_map or not self._cond_met(trig, progress):
                continue
            tx, ty = trig['x'], trig['y']
            vr = pg.Rect(tx * VIRT_TILE, ty * VIRT_TILE, VIRT_TILE, VIRT_TILE)
            active_trigs.append((vr, key))

        active_warps = []
        for wp in room.get('warps', []):
            if not wp.get('target'):
                continue
            vr = pg.Rect(wp['x'] * VIRT_TILE, wp['y'] * VIRT_TILE, VIRT_TILE, VIRT_TILE)
            pg.draw.rect(vsurf, (186, 120, 245), vr, width=1, border_radius=2)
            active_warps.append((vr, wp))

        room_encs = []
        if encounters:
            for enc in encounters:
                if enc.get('room') == room_id and enc.get('map', self.map_id) == self.map_id:
                    vr = pg.Rect(enc['x'] * VIRT_TILE, enc['y'] * VIRT_TILE, VIRT_TILE, VIRT_TILE)
                    if enc.get('kind') == 'enemy':
                        esurf = self._find_enemy_surf(enc.get('enemy', ''))
                        if esurf:
                            vsurf.blit(esurf, vr.topleft)
                        else:
                            pg.draw.circle(vsurf, (220, 62, 70), vr.center, 6)
                            pg.draw.circle(vsurf, (248, 224, 140), vr.center, 6, width=1)
                    room_encs.append((vr, enc))

        if draw_player:
            hero = self._tile_surfs.get('hero')
            hx = int(self.px * VIRT_W) - VIRT_TILE // 2
            hy = int(self.py * VIRT_H) - VIRT_TILE // 2
            if hero:
                vsurf.blit(hero, (hx, hy))
            else:
                pg.draw.rect(vsurf, (46, 178, 92), (hx + 2, hy + 2, 12, 12), border_radius=3)

        dst = ui.fit_rect(VIRT_W, VIRT_H, vp.inflate(-8, -8)) if ui else vp
        scaled = pg.transform.scale(vsurf, dst.size)
        screen.blit(scaled, dst)

        sx = dst.width / VIRT_W
        sy = dst.height / VIRT_H

        if record_interactive:
            edge_map = {
                'east': (pg.Rect(dst.right - 22, dst.centery - 45, 22, 90), neighbors.get('east'), 1, 0),
                'west': (pg.Rect(dst.x, dst.centery - 45, 22, 90), neighbors.get('west'), -1, 0),
                'north': (pg.Rect(dst.centerx - 55, dst.y, 110, 22), neighbors.get('north'), 0, -1),
                'south': (pg.Rect(dst.centerx - 55, dst.bottom - 22, 110, 22), neighbors.get('south'), 0, 1),
            }
            for dname, (er, target, dx, dy) in edge_map.items():
                if target:
                    self._door_rects.append((er, target, dx, dy))

        pad_rects = []
        for vr, key in active_trigs:
            sr = pg.Rect(
                dst.x + int(vr.x * sx),
                dst.y + int(vr.y * sy),
                max(16, int(vr.width * sx)),
                max(16, int(vr.height * sy)),
            )
            _, col = TRIGGER_STYLE.get(key, (key.title(), TEXT_GOLD))
            self._draw_trigger_dot(screen, sr, col, is_hover=(key == hover_key))
            pad_rects.append((sr, key))

        if record_interactive:
            self._active_enc_rects.clear()
        for vr, enc in room_encs:
            sr = pg.Rect(
                dst.x + int(vr.x * sx),
                dst.y + int(vr.y * sy),
                max(16, int(vr.width * sx)),
                max(16, int(vr.height * sy)),
            )
            if enc.get('kind') == 'ambush':
                # Stationary crimson/gold generic collective fight marker
                pts = [(sr.centerx, sr.y + 3), (sr.right - 3, sr.centery), (sr.centerx, sr.bottom - 3), (sr.x + 3, sr.centery)]
                pg.draw.polygon(screen, (14, 18, 26), [(x, y) for x, y in pts])
                pg.draw.polygon(screen, (220, 62, 70), pts)
                pg.draw.polygon(screen, TEXT_GOLD, pts, width=2)
            elif not self._find_enemy_surf(enc.get('enemy', '')):
                self._draw_trigger_dot(screen, sr, (220, 62, 70))
            if record_interactive:
                self._active_enc_rects.append((sr, enc))

        if record_interactive:
            for vr, wp in active_warps:
                sr = pg.Rect(
                    dst.x + int(vr.x * sx),
                    dst.y + int(vr.y * sy),
                    max(16, int(vr.width * sx)),
                    max(16, int(vr.height * sy)),
                )
                self._warp_rects.append((sr, wp))

        title_s = self.title_font.render(room.get('title', room_id), True, TEXT_MAIN)
        bg_t = pg.Rect(dst.x + 10, dst.y + 8, title_s.get_width() + 14, title_s.get_height() + 4)
        pg.draw.rect(screen, (14, 18, 26), bg_t, border_radius=4)
        screen.blit(title_s, (dst.x + 17, dst.y + 10))
        return pad_rects

    def _pad_rect(self, pad: dict, vp: pg.Rect) -> pg.Rect:
        pw = max(96, min(132, vp.width // 7))
        ph = max(44, min(58, vp.height // 8))
        cx = vp.x + int(pad['pos'][0] * vp.width)
        cy = vp.y + int(pad['pos'][1] * vp.height)
        return pg.Rect(cx - pw // 2, cy - ph // 2, pw, ph)

    def _player_rect(self, vp: pg.Rect) -> pg.Rect:
        size = 24
        cx = vp.x + int(self.px * vp.width)
        cy = vp.y + int(self.py * vp.height)
        return pg.Rect(cx - size // 2, cy - size // 2, size, size)

    def _render_room(self, surf: pg.Surface, rect: pg.Rect, room_id: str,
                     option_map: dict, hover_key: str | None = None,
                     draw_player: bool = True) -> list[tuple[pg.Rect, str]]:
        room = self.ROOMS[room_id]
        pg.draw.rect(surf, room['bg'], rect, border_radius=8)

        # Subtle Zelda-style tile grid
        tile = 36
        for gx in range(rect.x + tile, rect.right, tile):
            pg.draw.line(surf, room['grid'], (gx, rect.y + 8), (gx, rect.bottom - 8), 1)
        for gy in range(rect.y + tile, rect.bottom, tile):
            pg.draw.line(surf, room['grid'], (rect.x + 8, gy), (rect.right - 8, gy), 1)

        # Perimeter wall segments leaving center East/West doorway openings
        wt = 12
        open_top = rect.y + int(rect.height * 0.30)
        open_bot = rect.y + int(rect.height * 0.70)
        pg.draw.rect(surf, room['wall'], (rect.x, rect.y, rect.width, wt))
        pg.draw.rect(surf, room['wall'], (rect.x, rect.bottom - wt, rect.width, wt))

        if room['west'] is None:
            pg.draw.rect(surf, room['wall'], (rect.x, rect.y, wt, rect.height))
        else:
            pg.draw.rect(surf, room['wall'], (rect.x, rect.y, wt, open_top - rect.y))
            pg.draw.rect(surf, room['wall'], (rect.x, open_bot, wt, rect.bottom - open_bot))
            thresh = pg.Rect(rect.x, open_top, wt + 8, open_bot - open_top)
            arrow = self.pad_font.render(f"< {self.ROOMS[room['west']]['title']}", True, TEXT_CYAN)
            ar = arrow.get_rect(topleft=(rect.x + 26, rect.centery - arrow.get_height() // 2))
            surf.blit(arrow, ar)
            if draw_player:
                self._door_rects.append((ar.union(thresh).inflate(8, 8), room['west'], -1))

        if room['east'] is None:
            pg.draw.rect(surf, room['wall'], (rect.right - wt, rect.y, wt, rect.height))
        else:
            pg.draw.rect(surf, room['wall'], (rect.right - wt, rect.y, wt, open_top - rect.y))
            pg.draw.rect(surf, room['wall'], (rect.right - wt, open_bot, wt, rect.bottom - open_bot))
            thresh = pg.Rect(rect.right - wt - 8, open_top, wt + 8, open_bot - open_top)
            arrow = self.pad_font.render(f"{self.ROOMS[room['east']]['title']} >", True, TEXT_CYAN)
            ar = arrow.get_rect(topleft=(rect.right - arrow.get_width() - 26, rect.centery - arrow.get_height() // 2))
            surf.blit(arrow, ar)
            if draw_player:
                self._door_rects.append((ar.union(thresh).inflate(8, 8), room['east'], +1))

        # Room title badge
        title_s = self.title_font.render(room['title'], True, TEXT_MAIN)
        surf.blit(title_s, (rect.x + 20, rect.y + 16))

        # Active portal dots (unlabeled colored circles)
        pad_rects = []
        for pad in room['pads']:
            key = pad['key']
            if key not in option_map:
                continue
            pr = self._pad_rect(pad, rect)
            dot_r = pg.Rect(pr.centerx - 16, pr.centery - 16, 32, 32)
            self._draw_trigger_dot(surf, dot_r, pad['color'], is_hover=(key == hover_key), min_r=10, max_r=14)
            pad_rects.append((dot_r, key))

        # Simple Zelda-style hero sprite (green tunic + gold shield accent)
        if draw_player:
            p_rect = self._player_rect(rect)
            pg.draw.rect(surf, (46, 178, 92), p_rect, border_radius=5)
            pg.draw.rect(surf, (236, 244, 238), p_rect, width=2, border_radius=5)
            # Facing visor / eye accent
            fx, fy = self.facing
            eye_r = pg.Rect(p_rect.centerx + fx * 6 - 4, p_rect.centery + fy * 6 - 4, 8, 8)
            pg.draw.rect(surf, TEXT_GOLD, eye_r, border_radius=2)

        hint = "[WASD / Arrows] Walk   |   Walk into pad or Click to open   |   [M] Text Menu"
        hint_s = self.hint_font.render(hint, True, TEXT_MUTED)
        surf.blit(hint_s, (rect.x + 20, rect.bottom - 28))
        return pad_rects

    def _slide_transition(self, ui, option_map: dict, target_room: str,
                          dx: int, dy: int = 0, progress: int | None = None,
                          encounters: list[dict] | None = None) -> None:
        """Zelda-style horizontal/vertical room slide."""
        old_room = self.room
        duration = 0.28
        start = time.perf_counter()

        def _draw_slide(screen: pg.Surface, vp: pg.Rect) -> None:
            t = min(1.0, (time.perf_counter() - start) / duration)
            eased = 1.0 - (1.0 - t) ** 2
            off_x = int(vp.width * eased) * dx
            off_y = int(vp.height * eased) * dy

            old_surf = pg.Surface(vp.size)
            new_surf = pg.Surface(vp.size)
            local_rect = pg.Rect(0, 0, vp.width, vp.height)
            if self._custom_world:
                self._render_custom_room(old_surf, local_rect, old_room, option_map, draw_player=False, record_interactive=False, progress=progress, encounters=encounters)
                self._render_custom_room(new_surf, local_rect, target_room, option_map, draw_player=False, record_interactive=False, progress=progress, encounters=encounters)
            else:
                self._render_room(old_surf, local_rect, old_room, option_map, draw_player=False)
                self._render_room(new_surf, local_rect, target_room, option_map, draw_player=False)

            prev_clip = screen.get_clip()
            screen.set_clip(vp)
            screen.blit(old_surf, (vp.x - off_x, vp.y - off_y))
            screen.blit(new_surf, (vp.x + (vp.width * dx) - off_x, vp.y + (vp.height * dy) - off_y))
            screen.set_clip(prev_clip)

        ui.set_viewport_drawer(_draw_slide)
        try:
            while (time.perf_counter() - start) < duration:
                ui.poll_events()
                ui.present(force=True)
                ui.clock.tick(60)
        finally:
            ui.set_viewport_drawer(None)

        self.room = target_room
        if self._custom_world:
            cur_tx = int(self.px * VIRT_COLS)
            cur_ty = int(self.py * VIRT_ROWS)
            prefer = None
            if dx > 0:
                cur_tx, prefer = 1, 'col'
            elif dx < 0:
                cur_tx, prefer = VIRT_COLS - 2, 'col'
            if dy > 0:
                cur_ty, prefer = 1, 'row'
            elif dy < 0:
                cur_ty, prefer = VIRT_ROWS - 2, 'row'
            self.px, self.py = self._find_safe_spawn(cur_tx, cur_ty, target_room, prefer_axis=prefer, progress=progress)
        else:
            if dx > 0:
                self.px = 1.5 / VIRT_COLS
            elif dx < 0:
                self.px = (VIRT_COLS - 1.5) / VIRT_COLS
            if dy > 0:
                self.py = 1.5 / VIRT_ROWS
            elif dy < 0:
                self.py = (VIRT_ROWS - 1.5) / VIRT_ROWS
        self._last_pad_key = None
        self._warp_latch = None
        self._mark_visited(self.map_world_num, self.map_id if self._custom_world else 'overworld', target_room)

    def _warp_transition(self, ui, option_map: dict, target: dict,
                         progress: int | None = None,
                         encounters: list[dict] | None = None) -> bool:
        """Zelda-style fade transition across rooms, sub-maps, or worlds."""
        tw = int(target.get('world', self.map_world_num))
        tm = target.get('map', self.map_id)
        tr = target.get('room', self.room)
        tx = int(target.get('x', 11))
        ty = int(target.get('y', 5))

        bundle = self._world_bundles.get(tw) or self._load_bundle(tw)
        if not bundle or tm not in bundle.get('maps', {}) or tr not in bundle['maps'][tm].get('rooms', {}):
            return False

        duration = 0.24
        start = time.perf_counter()

        def _draw_fade(screen: pg.Surface, vp: pg.Rect) -> None:
            t = min(1.0, (time.perf_counter() - start) / duration)
            if t < 0.5:
                self._render_custom_room(screen, vp, self.room, option_map, draw_player=False, record_interactive=False, progress=progress, encounters=encounters)
                alpha = int((t / 0.5) * 255)
            else:
                self._render_custom_room(screen, vp, tr, option_map, draw_player=False, record_interactive=False, progress=progress, encounters=encounters)
                alpha = int(((1.0 - t) / 0.5) * 255)
            fade = pg.Surface(vp.size, pg.SRCALPHA)
            fade.fill((8, 10, 16, max(0, min(255, alpha))))
            screen.blit(fade, vp.topleft)

        # Switch data halfway if needed
        switched = False

        def _draw_fade_checked(screen: pg.Surface, vp: pg.Rect) -> None:
            nonlocal switched
            t = min(1.0, (time.perf_counter() - start) / duration)
            if t >= 0.5 and not switched:
                self.map_world_num = tw
                self.map_id = tm
                self._custom_world = bundle['maps'][tm]
                self.room = tr
                switched = True
            _draw_fade(screen, vp)

        ui.set_viewport_drawer(_draw_fade_checked)
        try:
            while (time.perf_counter() - start) < duration:
                ui.poll_events()
                ui.present(force=True)
                ui.clock.tick(60)
        finally:
            ui.set_viewport_drawer(None)

        self.map_world_num = tw
        self.map_id = tm
        self._custom_world = bundle['maps'][tm]
        self.room = tr
        raw_px = (tx + 0.5) / VIRT_COLS
        raw_py = (ty + 0.5) / VIRT_ROWS
        if self._collides_solid(raw_px, raw_py, tr, progress=progress):
            self.px, self.py = self._find_safe_spawn(tx, ty, tr, progress=progress)
        else:
            self.px, self.py = raw_px, raw_py
        self._last_pad_key = None
        self._warp_latch = (tw, tm, tr, tx, ty)
        self._mark_visited(tw, tm, tr)
        return True

    def _build_minimap_thumb(self, room_id: str, room_data: dict, option_map: dict,
                             cell_w: int, cell_h: int, custom_active: bool,
                             progress: int | None = None) -> pg.Surface:
        """Render a miniature overworld room with Z-layer tiles and accessible dots only."""
        if custom_active:
            vsurf = pg.Surface((VIRT_W, VIRT_H))
            vsurf.fill((20, 24, 34))
            for ty in range(VIRT_ROWS):
                for tx in range(VIRT_COLS):
                    for tid in self._tile_stack(room_data, tx, ty, progress=progress):
                        tsurf = self._tile_surfs.get(tid)
                        if tsurf:
                            vsurf.blit(tsurf, (tx * VIRT_TILE, ty * VIRT_TILE))
            surf = pg.transform.scale(vsurf, (cell_w, cell_h))
            for trig in room_data.get('triggers', []):
                key = trig.get('key')
                if key not in option_map or not self._cond_met(trig, progress):
                    continue
                _, col = TRIGGER_STYLE.get(key, (key, TEXT_GOLD))
                cx = int(((trig['x'] + 0.5) / VIRT_COLS) * cell_w)
                cy = int(((trig['y'] + 0.5) / VIRT_ROWS) * cell_h)
                r = max(3, min(6, min(cell_w, cell_h) // 14))
                pg.draw.circle(surf, (12, 16, 24), (cx, cy), r + 1)
                pg.draw.circle(surf, col, (cx, cy), r)
        else:
            surf = pg.Surface((cell_w, cell_h))
            surf.fill(room_data.get('bg', (26, 33, 46)))
            for pad in room_data.get('pads', []):
                key = pad.get('key')
                if key not in option_map:
                    continue
                cx = int(pad['pos'][0] * cell_w)
                cy = int(pad['pos'][1] * cell_h)
                r = max(4, min(6, min(cell_w, cell_h) // 12))
                pg.draw.circle(surf, (12, 16, 24), (cx, cy), r + 1)
                pg.draw.circle(surf, pad['color'], (cx, cy), r)
        return surf

    def _collect_minimap_rooms(self, world_num: int, custom_active: bool) -> dict[str, dict]:
        """Return ONLY visited rooms directly on the overworld map (never dungeons/submaps)."""
        visited = self._visited_rooms.get(world_num, set())
        if custom_active:
            bundle = self._world_bundles.get(world_num) or self._load_bundle(world_num)
            ow_rooms = (bundle or {}).get('maps', {}).get('overworld', {}).get('rooms', {})
            return {
                rid: r for rid, r in ow_rooms.items()
                if rid in visited and r.get('grid_pos') is not None
            }
        fb_rooms = {
            'town': {
                'title': self.ROOMS['town']['title'],
                'bg': self.ROOMS['town']['bg'],
                'grid_pos': [0, 0],
                'pads': self.ROOMS['town']['pads'],
                'triggers': [{'key': p['key'], 'x': int(p['pos'][0] * VIRT_COLS), 'y': int(p['pos'][1] * VIRT_ROWS)}
                             for p in self.ROOMS['town']['pads']],
            },
            'wilds': {
                'title': self.ROOMS['wilds']['title'],
                'bg': self.ROOMS['wilds']['bg'],
                'grid_pos': [1, 0],
                'pads': self.ROOMS['wilds']['pads'],
                'triggers': [{'key': p['key'], 'x': int(p['pos'][0] * VIRT_COLS), 'y': int(p['pos'][1] * VIRT_ROWS)}
                             for p in self.ROOMS['wilds']['pads']],
            },
        }
        return {rid: r for rid, r in fb_rooms.items() if rid in visited}

    def _show_overworld_map(self, ui, option_map: dict, world_num: int,
                            custom_active: bool, world_obj=None) -> None:
        """Open a navigable overworld minimap & accessible-dot legend inside the viewport."""
        self._sync_visited(world_num, world_obj)
        vis_rooms = self._collect_minimap_rooms(world_num, custom_active)
        if not vis_rooms:
            return

        accessible_keys = [k for k in TRIGGER_STYLE if k in option_map]
        selected_rid = self.room if (self.map_id == 'overworld' and self.room in vis_rooms) else next(iter(vis_rooms))
        progress = getattr(getattr(world_obj, 'pc', None), 'progress', None)

        zoom = 1.0
        base_w, base_h, gap = 144, 66, 6
        pan_x = 0.0
        pan_y = 0.0
        need_center = True
        dragging = False
        drag_moved = False
        drag_start = (0, 0)
        last_mouse = (0, 0)
        thumb_cache: dict[tuple[str, int, int], pg.Surface] = {}
        room_rects: dict[str, pg.Rect] = {}
        btn_rects: dict[str, pg.Rect] = {}

        def _center_on(rid: str, map_rect: pg.Rect) -> None:
            nonlocal pan_x, pan_y
            gp = vis_rooms[rid]['grid_pos']
            cw = max(64, int(base_w * zoom))
            ch = max(30, int(base_h * zoom))
            step_x = cw + gap
            step_y = ch + gap
            pan_x = gp[0] * step_x + cw / 2.0 - map_rect.width / 2.0
            pan_y = gp[1] * step_y + ch / 2.0 - map_rect.height / 2.0

        def _step_selection(dx: int, dy: int, map_rect: pg.Rect) -> None:
            nonlocal selected_rid
            cur_gp = vis_rooms[selected_rid]['grid_pos']
            best_rid = None
            best_score = None
            for rid, r in vis_rooms.items():
                if rid == selected_rid:
                    continue
                gp = r['grid_pos']
                vx = gp[0] - cur_gp[0]
                vy = gp[1] - cur_gp[1]
                if (dx > 0 and vx <= 0) or (dx < 0 and vx >= 0):
                    continue
                if (dy > 0 and vy <= 0) or (dy < 0 and vy >= 0):
                    continue
                if dx != 0 and abs(vy) > abs(vx):
                    continue
                if dy != 0 and abs(vx) > abs(vy):
                    continue
                dist = abs(vx) * 2 + abs(vy) if dx else abs(vy) * 2 + abs(vx)
                if best_score is None or dist < best_score:
                    best_score = dist
                    best_rid = rid
            if best_rid:
                selected_rid = best_rid
                _center_on(selected_rid, map_rect)

        def _draw_minimap(screen: pg.Surface, vp: pg.Rect) -> None:
            nonlocal need_center
            pg.draw.rect(screen, (14, 18, 28), vp, border_radius=8)
            pg.draw.rect(screen, BORDER_STAGE, vp, width=2, border_radius=8)

            side_w = max(210, min(280, vp.width // 3))
            map_rect = pg.Rect(vp.x + 10, vp.y + 10, max(160, vp.width - side_w - 26), max(120, vp.height - 20))
            side_rect = pg.Rect(map_rect.right + 8, vp.y + 10, side_w - 2, vp.height - 20)

            if need_center:
                _center_on(selected_rid, map_rect)
                need_center = False

            pg.draw.rect(screen, (10, 13, 20), map_rect, border_radius=6)
            cw = max(64, int(base_w * zoom))
            ch = max(30, int(base_h * zoom))
            step_x = cw + gap
            step_y = ch + gap

            prev_clip = screen.get_clip()
            screen.set_clip(map_rect)
            room_rects.clear()
            for rid, rdata in vis_rooms.items():
                gx, gy = rdata['grid_pos']
                rx = map_rect.x + int(gx * step_x - pan_x)
                ry = map_rect.y + int(gy * step_y - pan_y)
                rr = pg.Rect(rx, ry, cw, ch)
                room_rects[rid] = rr
                if not rr.colliderect(map_rect):
                    continue
                ckey = (rid, cw, ch)
                thumb = thumb_cache.get(ckey)
                if thumb is None:
                    thumb = self._build_minimap_thumb(rid, rdata, option_map, cw, ch, custom_active, progress=progress)
                    thumb_cache[ckey] = thumb
                screen.blit(thumb, rr.topleft)
                is_sel = (rid == selected_rid)
                is_cur = (rid == self.room and (not custom_active or self.map_id == 'overworld'))
                b_col = TEXT_GOLD if is_sel else (TEXT_GREEN if is_cur else (66, 82, 108))
                pg.draw.rect(screen, b_col, rr, width=(2 if (is_sel or is_cur) else 1), border_radius=2)
                if is_cur:
                    px_m = rr.x + int(self.px * cw)
                    py_m = rr.y + int(self.py * ch)
                    pg.draw.circle(screen, (240, 250, 240), (px_m, py_m), 4)
                    pg.draw.circle(screen, (46, 200, 96), (px_m, py_m), 3)

            hdr_s = self.hint_font.render(f"Overworld Areas Discovered: {len(vis_rooms)}", True, TEXT_MUTED)
            screen.blit(hdr_s, (map_rect.x + 8, map_rect.y + 6))
            screen.set_clip(prev_clip)
            pg.draw.rect(screen, (52, 66, 92), map_rect, width=1, border_radius=6)

            # Right panel: Selected room details + Accessible Icon Legend + Controls
            pg.draw.rect(screen, (20, 26, 38), side_rect, border_radius=6)
            pg.draw.rect(screen, (54, 68, 94), side_rect, width=1, border_radius=6)

            sx0 = side_rect.x + 12
            sy0 = side_rect.y + 10
            title_s = self.title_font.render("TOWN OVERWORLD MAP", True, TEXT_GOLD)
            screen.blit(title_s, (sx0, sy0))
            sy0 += 24

            sel_room = vis_rooms[selected_rid]
            sel_gp = sel_room['grid_pos']
            loc_tag = " (Here)" if (selected_rid == self.room and (not custom_active or self.map_id == 'overworld')) else ""
            area_s = self.pad_font.render(f"{sel_room.get('title', selected_rid)}{loc_tag}", True, TEXT_MAIN)
            screen.blit(area_s, (sx0, sy0))
            sy0 += 17
            coord_s = self.hint_font.render(f"Grid: [{sel_gp[0]}, {sel_gp[1]}]", True, TEXT_MUTED)
            screen.blit(coord_s, (sx0, sy0))
            sy0 += 18

            room_keys = []
            seen_rk = set()
            for trig in sel_room.get('triggers', []):
                tk = trig.get('key')
                if tk in option_map and self._cond_met(trig, progress) and tk not in seen_rk:
                    seen_rk.add(tk)
                    room_keys.append(tk)
            if room_keys:
                in_s = self.hint_font.render("In this area:", True, TEXT_CYAN)
                screen.blit(in_s, (sx0, sy0))
                sy0 += 16
                for tk in room_keys[:5]:
                    lbl, col = TRIGGER_STYLE.get(tk, (tk.title(), TEXT_GOLD))
                    pg.draw.circle(screen, col, (sx0 + 7, sy0 + 7), 5)
                    ls = self.hint_font.render(lbl, True, TEXT_MAIN)
                    screen.blit(ls, (sx0 + 18, sy0))
                    sy0 += 15
            else:
                none_s = self.hint_font.render("No accessible icons here", True, TEXT_MUTED)
                screen.blit(none_s, (sx0, sy0))
                sy0 += 17

            sy0 += 6
            pg.draw.line(screen, (52, 66, 92), (sx0, sy0), (side_rect.right - 12, sy0), 1)
            sy0 += 8

            leg_hdr = self.pad_font.render("DOT COLOR LEGEND", True, TEXT_CYAN)
            screen.blit(leg_hdr, (sx0, sy0))
            sy0 += 20
            for k in accessible_keys:
                if sy0 > side_rect.bottom - 58:
                    break
                lbl, col = TRIGGER_STYLE[k]
                pg.draw.circle(screen, (12, 16, 24), (sx0 + 7, sy0 + 7), 6)
                pg.draw.circle(screen, col, (sx0 + 7, sy0 + 7), 5)
                ls = self.hint_font.render(lbl, True, TEXT_MAIN)
                screen.blit(ls, (sx0 + 20, sy0))
                sy0 += 17

            btn_y = side_rect.bottom - 34
            btn_rects.clear()
            bx = sx0
            for bkey, blbl, bw in [('zoom_out', '-', 26), ('zoom_in', '+', 26), ('center', 'Center', 62), ('close', 'Close', 60)]:
                br = pg.Rect(bx, btn_y, bw, 24)
                btn_rects[bkey] = br
                bg_b = (86, 46, 54) if bkey == 'close' else (36, 48, 68)
                pg.draw.rect(screen, bg_b, br, border_radius=4)
                pg.draw.rect(screen, BORDER_STAGE, br, width=1, border_radius=4)
                bs = self.hint_font.render(blbl, True, TEXT_MAIN)
                screen.blit(bs, bs.get_rect(center=br.center))
                bx += bw + 6

            self._minimap_state = {
                'visible_rooms': set(vis_rooms.keys()),
                'legend_keys': list(accessible_keys),
                'selected': selected_rid,
                'buttons': dict(btn_rects),
                'room_rects': dict(room_rects),
            }

        self._minimap_state = {
            'visible_rooms': set(vis_rooms.keys()),
            'legend_keys': list(accessible_keys),
            'selected': selected_rid,
            'buttons': {},
            'room_rects': {},
        }
        ui.set_viewport_drawer(_draw_minimap)
        ui.present(force=True)
        try:
            while True:
                for ev in ui.poll_events():
                    if ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1:
                        if btn_rects.get('close') and btn_rects['close'].collidepoint(ev.pos):
                            return
                        if btn_rects.get('center') and btn_rects['center'].collidepoint(ev.pos):
                            if self.room in vis_rooms and (not custom_active or self.map_id == 'overworld'):
                                selected_rid = self.room
                            need_center = True
                            continue
                        if btn_rects.get('zoom_in') and btn_rects['zoom_in'].collidepoint(ev.pos):
                            zoom = min(2.2, zoom + 0.25)
                            need_center = True
                            continue
                        if btn_rects.get('zoom_out') and btn_rects['zoom_out'].collidepoint(ev.pos):
                            zoom = max(0.45, zoom - 0.25)
                            need_center = True
                            continue
                        dragging = True
                        drag_moved = False
                        drag_start = ev.pos
                        last_mouse = ev.pos
                    elif ev.type == pg.MOUSEMOTION and dragging:
                        dxm = ev.pos[0] - last_mouse[0]
                        dym = ev.pos[1] - last_mouse[1]
                        if abs(ev.pos[0] - drag_start[0]) > 4 or abs(ev.pos[1] - drag_start[1]) > 4:
                            drag_moved = True
                        pan_x -= dxm
                        pan_y -= dym
                        last_mouse = ev.pos
                    elif ev.type == pg.MOUSEBUTTONUP and ev.button == 1:
                        if dragging and not drag_moved:
                            for rid, rr in room_rects.items():
                                if rr.collidepoint(ev.pos):
                                    selected_rid = rid
                                    break
                        dragging = False
                    elif ev.type == pg.MOUSEWHEEL:
                        zoom = max(0.45, min(2.2, zoom + ev.y * 0.15))
                        need_center = True
                    elif ev.type == pg.KEYDOWN:
                        if ev.key in (pg.K_ESCAPE, pg.K_BACKSPACE, pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE, pg.K_m):
                            return
                        if ev.key == pg.K_c:
                            if self.room in vis_rooms and (not custom_active or self.map_id == 'overworld'):
                                selected_rid = self.room
                            need_center = True
                        elif ev.key in (pg.K_EQUALS, pg.K_PLUS, pg.K_KP_PLUS):
                            zoom = min(2.2, zoom + 0.25)
                            need_center = True
                        elif ev.key in (pg.K_MINUS, pg.K_KP_MINUS):
                            zoom = max(0.45, zoom - 0.25)
                            need_center = True
                        else:
                            vp_now = ui.viewport_rect
                            sw = max(210, min(280, vp_now.width // 3))
                            mr = pg.Rect(vp_now.x + 10, vp_now.y + 10, max(160, vp_now.width - sw - 26), max(120, vp_now.height - 20))
                            if ev.key in (pg.K_d, pg.K_RIGHT):
                                _step_selection(1, 0, mr)
                            elif ev.key in (pg.K_a, pg.K_LEFT):
                                _step_selection(-1, 0, mr)
                            elif ev.key in (pg.K_s, pg.K_DOWN):
                                _step_selection(0, 1, mr)
                            elif ev.key in (pg.K_w, pg.K_UP):
                                _step_selection(0, -1, mr)
                ui.present(force=True)
                ui.clock.tick(60)
        finally:
            ui.set_viewport_drawer(None)

    def draw_story_backdrop(self, screen: pg.Surface, vp: pg.Rect, progress: int | None = None) -> None:
        """Draw the current room cleanly behind chapter dialogue without triggering UI rects."""
        if self._custom_world:
            bonus = self._bonus_encounters.get(self.map_world_num, [])
            self._render_custom_room(
                screen, vp, self.room, {}, draw_player=True,
                record_interactive=False, progress=progress, encounters=bonus,
            )
        else:
            self._render_room(screen, vp, self.room, {}, draw_player=True)

    def _step_hub_movement(self, ui, dt: float, custom_active: bool, option_map: dict,
                           world_obj=None, progress: int | None = None,
                           encounters: list[dict] | None = None) -> bool:
        """Advance continuous player movement and handle edge slides; return True if room slid."""
        keys = pg.key.get_pressed()
        dx = (1 if (keys[pg.K_d] or keys[pg.K_RIGHT]) else 0) - (1 if (keys[pg.K_a] or keys[pg.K_LEFT]) else 0)
        dy = (1 if (keys[pg.K_s] or keys[pg.K_DOWN]) else 0) - (1 if (keys[pg.K_w] or keys[pg.K_UP]) else 0)
        if not (dx or dy):
            return False

        self.facing = (dx, dy)
        diag = 0.7071 if (dx and dy) else 1.0
        tile_speed = 6.0

        if custom_active:
            step_x = (dx * tile_speed * diag / VIRT_COLS) * dt
            step_y = (dy * tile_speed * diag / VIRT_ROWS) * dt
            nx = max(0.02, min(0.98, self.px + step_x))
            if not self._collides_solid(nx, self.py, self.room, progress=progress):
                self.px = nx
            ny = max(0.04, min(0.96, self.py + step_y))
            if not self._collides_solid(self.px, ny, self.room, progress=progress):
                self.py = ny

            nb = self._custom_neighbors(self.room, progress=progress)
            slides = [
                ('east', self.px >= 0.96, +1, 0),
                ('west', self.px <= 0.04, -1, 0),
                ('south', self.py >= 0.94, 0, +1),
                ('north', self.py <= 0.06, 0, -1),
            ]
            for dname, hit, sdx, sdy in slides:
                if dname in nb and hit:
                    self._slide_transition(ui, option_map, nb[dname], sdx, sdy, progress=progress, encounters=encounters)
                    self._mark_visited(self.map_world_num, self.map_id, self.room, world_obj)
                    self._save_pc_map_state(getattr(world_obj, 'pc', None), self.map_world_num, self.map_id, self.room, self.px, self.py)
                    return True
            self._save_pc_map_state(getattr(world_obj, 'pc', None), self.map_world_num, self.map_id, self.room, self.px, self.py)
            return False

        vp = ui.viewport_rect
        aspect = vp.height / max(1, vp.width)
        spd_y = 0.50 * diag
        spd_x = spd_y * aspect
        self.px += dx * spd_x * dt
        self.py = max(0.07, min(0.93, self.py + dy * spd_y * dt))
        room = self.ROOMS[self.room]
        in_doorway_y = (0.30 <= self.py <= 0.70)
        if room['east'] and self.px >= 0.945 and in_doorway_y:
            self._slide_transition(ui, option_map, room['east'], +1, 0)
            self._mark_visited(self.map_world_num, 'overworld', self.room, world_obj)
            return True
        if room['west'] and self.px <= 0.055 and in_doorway_y:
            self._slide_transition(ui, option_map, room['west'], -1, 0)
            self._mark_visited(self.map_world_num, 'overworld', self.room, world_obj)
            return True
        self.px = max(0.05, min(0.95, self.px))
        return False

    def _current_player_hit_rect(self, ui, custom_active: bool) -> pg.Rect:
        if custom_active:
            dst = ui.fit_rect(VIRT_W, VIRT_H, ui.viewport_rect.inflate(-8, -8))
            return pg.Rect(dst.x + int(self.px * dst.width) - 10, dst.y + int(self.py * dst.height) - 10, 20, 20)
        return self._player_rect(ui.viewport_rect)

    def run_story_encounter(self, battle_obj, player, world_obj, progress: int, wave: int,
                            mon_list: list, dialog=None, collective: bool = False,
                            surprise: bool = False, boss_dialog=None) -> tuple[bool, bool | None]:
        """Run interactive map exploration for story wave monsters; return (handled, survived)."""
        import copy as _copy
        world_num = getattr(world_obj, 'number', 1)
        self._sync_visited(world_num, world_obj)
        if not self._load_custom_world(world_num, world_obj=world_obj):
            return False, None

        bundle = self._world_bundles.get(self.map_world_num) or self._load_bundle(self.map_world_num)
        matched = []
        for mid, mdata in (bundle or {}).get('maps', {}).items():
            for rid, rdata in mdata.get('rooms', {}).items():
                for idx, ev in enumerate(rdata.get('story_events', [])):
                    ev_wave = int(ev.get('wave', 1) or 1)
                    if (
                        ev.get('kind') in ('enemy', 'ambush')
                        and ev.get('ch') == progress
                        and ev_wave == wave
                    ):
                        matched.append((mid, rid, idx, ev))
        if not matched:
            return False, None

        pool = list(mon_list)
        all_enemies = getattr(battle_obj, 'all_monsters', [])
        active_encs: list[dict] = []
        for mid, rid, idx, ev in matched:
            if ev['kind'] == 'enemy':
                ename = ev.get('enemy', '').strip().lower()
                picked = next((i for i, m in enumerate(pool) if m.name.lower() == ename), None)
                if picked is not None:
                    mon = pool.pop(picked)
                else:
                    tmpl = next((m for m in all_enemies if m.name.lower() == ename), None)
                    if tmpl is None:
                        continue
                    mon = _copy.deepcopy(tmpl)
                active_encs.append({
                    'eid': f"{mid}:{rid}:{idx}",
                    'map': mid, 'room': rid, 'x': int(ev['x']), 'y': int(ev['y']),
                    'kind': 'enemy', 'enemy': mon.name,
                    'monsters': [mon], 'collective': False,
                    'surprise': surprise, 'boss_dialog': boss_dialog,
                })
        for mid, rid, idx, ev in matched:
            if ev['kind'] == 'ambush':
                grp = pool if pool else [_copy.deepcopy(m) for m in mon_list]
                pool = []
                if not grp:
                    continue
                active_encs.append({
                    'eid': f"{mid}:{rid}:{idx}",
                    'map': mid, 'room': rid, 'x': int(ev['x']), 'y': int(ev['y']),
                    'kind': 'ambush', 'enemy': '',
                    'monsters': grp, 'collective': True,
                    'surprise': surprise, 'boss_dialog': boss_dialog,
                })

        if not active_encs:
            return False, None

        from collections import Counter as _Counter
        required_counts = _Counter(m.name.lower() for m in mon_list)
        available_counts = _Counter()
        for enc in active_encs:
            for m in enc['monsters']:
                available_counts[m.name.lower()] += 1
        effective_required = {
            name: min(cnt, available_counts[name])
            for name, cnt in required_counts.items()
            if available_counts[name] > 0
        }
        defeated_counts = _Counter()

        def _objective_met() -> bool:
            if not effective_required:
                return not active_encs
            return all(defeated_counts[name] >= cnt for name, cnt in effective_required.items())

        ui = get_ui()
        enc_map_opt = {'map': _MAP_SENTINEL} if self.map_id == 'overworld' else {}
        enc_latch: str | None = None
        self._sync_bonus(self.map_world_num, world_obj)

        def _display_encs() -> list[dict]:
            active_eids = {e['eid'] for e in active_encs}
            extra = [b for b in self._bonus_encounters.get(self.map_world_num, []) if b['eid'] not in active_eids]
            return active_encs + extra

        def _draw_enc(screen: pg.Surface, vp: pg.Rect) -> None:
            self._door_rects.clear()
            self._warp_rects.clear()
            self._active_pad_rects = self._render_custom_room(
                screen, vp, self.room, enc_map_opt,
                progress=progress, encounters=_display_encs(),
            )

        def _trigger_enc(enc: dict) -> tuple[bool, bool | None]:
            nonlocal enc_latch
            is_bonus = bool(enc.get('is_bonus'))
            if is_bonus:
                mons = []
                for mname in enc.get('monster_names', []):
                    tmpl = next((m for m in all_enemies if m.name.lower() == mname.lower()), None)
                    if tmpl is not None:
                        mons.append(_copy.deepcopy(tmpl))
                if not mons:
                    self._remove_bonus_encounter(enc['eid'], player)
                    return False, None
            else:
                mons = list(enc['monsters'])
            battle_obj._in_map_encounter = True
            try:
                alive = battle_obj.battle(
                    mons,
                    dialog=None,
                    collective=bool(enc.get('collective', False)),
                    surprise=bool(enc.get('surprise', False)),
                    boss_dialog=None if is_bonus else enc.get('boss_dialog'),
                )
            finally:
                battle_obj._in_map_encounter = False
            if not alive:
                return True, False
            if getattr(battle_obj, 'last_outcome', 'victory') == 'ran':
                enc_latch = enc['eid']
                return False, None
            enc_latch = None
            if is_bonus:
                self._remove_bonus_encounter(enc['eid'], player)
                return False, None
            active_encs[:] = [e for e in active_encs if e['eid'] != enc['eid']]
            for m in enc['monsters']:
                defeated_counts[m.name.lower()] += 1
            if _objective_met() or not active_encs:
                if active_encs:
                    self._add_bonus_encounters(self.map_world_num, active_encs, player=player)
                self._save_pc_map_state(player, self.map_world_num, self.map_id, self.room, self.px, self.py)
                return True, True
            return False, None

        ui.set_viewport_drawer(_draw_enc)
        ui.present(force=True)
        last_t = time.perf_counter()

        try:
            while active_encs:
                now = time.perf_counter()
                dt = min(0.05, now - last_t)
                last_t = now

                for ev in ui.poll_events():
                    if ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1:
                        hit_ui = False
                        for pr, key in self._active_pad_rects:
                            if pr.collidepoint(ev.pos) and key == 'map':
                                self._show_overworld_map(ui, enc_map_opt, self.map_world_num, True, world_obj=world_obj)
                                ui.set_viewport_drawer(_draw_enc)
                                last_t = time.perf_counter()
                                hit_ui = True
                                break
                        if hit_ui:
                            continue
                        engaged = False
                        for sr, enc in list(self._active_enc_rects):
                            if sr.collidepoint(ev.pos):
                                done, res = _trigger_enc(enc)
                                if done:
                                    return True, res
                                ui.set_viewport_drawer(_draw_enc)
                                last_t = time.perf_counter()
                                engaged = True
                                break
                        if engaged:
                            continue
                        warped = False
                        for wr, wp in self._warp_rects:
                            if wr.collidepoint(ev.pos) and wp.get('target'):
                                if self._warp_transition(ui, enc_map_opt, wp['target'], progress=progress, encounters=_display_encs()):
                                    self._mark_visited(self.map_world_num, self.map_id, self.room, world_obj)
                                    self._save_pc_map_state(player, self.map_world_num, self.map_id, self.room, self.px, self.py)
                                    ui.set_viewport_drawer(_draw_enc)
                                    last_t = time.perf_counter()
                                    warped = True
                                break
                        if warped:
                            continue
                        for door in self._door_rects:
                            dr, target_room = door[0], door[1]
                            ddx = door[2]
                            ddy = door[3] if len(door) > 3 else 0
                            if dr.collidepoint(ev.pos):
                                self._slide_transition(ui, enc_map_opt, target_room, ddx, ddy, progress=progress, encounters=_display_encs())
                                self._mark_visited(self.map_world_num, self.map_id, self.room, world_obj)
                                self._save_pc_map_state(player, self.map_world_num, self.map_id, self.room, self.px, self.py)
                                ui.set_viewport_drawer(_draw_enc)
                                last_t = time.perf_counter()
                                break
                    elif ev.type == pg.KEYDOWN and ev.key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                        p_rect = self._current_player_hit_rect(ui, True)
                        for sr, enc in list(self._active_enc_rects):
                            if p_rect.colliderect(sr.inflate(16, 16)):
                                done, res = _trigger_enc(enc)
                                if done:
                                    return True, res
                                ui.set_viewport_drawer(_draw_enc)
                                last_t = time.perf_counter()
                                break

                if self._step_hub_movement(ui, dt, True, enc_map_opt, world_obj=world_obj, progress=progress, encounters=_display_encs()):
                    ui.set_viewport_drawer(_draw_enc)
                    last_t = time.perf_counter()
                    continue

                p_rect = self._current_player_hit_rect(ui, True)
                touching_eid = None
                for sr, enc in list(self._active_enc_rects):
                    if p_rect.colliderect(sr):
                        touching_eid = enc['eid']
                        if enc['eid'] != enc_latch:
                            done, res = _trigger_enc(enc)
                            if done:
                                return True, res
                            ui.set_viewport_drawer(_draw_enc)
                            last_t = time.perf_counter()
                        break
                if touching_eid != enc_latch and touching_eid is None:
                    enc_latch = None

                # Warp check
                cur_tx = max(0, min(VIRT_COLS - 1, int(self.px * VIRT_COLS)))
                cur_ty = max(0, min(VIRT_ROWS - 1, int(self.py * VIRT_ROWS)))
                cur_pos_key = (self.map_world_num, self.map_id, self.room, cur_tx, cur_ty)
                if self._warp_latch and self._warp_latch != cur_pos_key:
                    self._warp_latch = None
                if self._warp_latch is None:
                    room_warps = self._custom_world['rooms'][self.room].get('warps', [])
                    hit_wp = next((w for w in room_warps if w.get('target') and w['x'] == cur_tx and w['y'] == cur_ty), None)
                    if hit_wp and self._warp_transition(ui, enc_map_opt, hit_wp['target'], progress=progress, encounters=_display_encs()):
                        self._mark_visited(self.map_world_num, self.map_id, self.room, world_obj)
                        self._save_pc_map_state(player, self.map_world_num, self.map_id, self.room, self.px, self.py)
                        ui.set_viewport_drawer(_draw_enc)
                        last_t = time.perf_counter()
                        continue

                ui.present(force=True)
                ui.clock.tick(60)
            return True, True
        finally:
            self._active_enc_rects.clear()
            ui.set_viewport_drawer(None)

    def pick_action(self, world_options: list, world_obj=None):
        """Run the interactive Zelda hub until the player triggers a world option."""
        ui = get_ui()
        world_num = getattr(world_obj, 'number', 1)
        pc = getattr(world_obj, 'pc', None)
        progress = getattr(pc, 'progress', None) if pc is not None else None
        self._sync_visited(world_num, world_obj)
        custom_active = self._load_custom_world(world_num, world_obj=world_obj)
        self._sync_bonus(self.map_world_num, world_obj)
        self._mark_visited(self.map_world_num, self.map_id if custom_active else 'overworld', self.room, world_obj)
        if custom_active:
            self._save_pc_map_state(pc, self.map_world_num, self.map_id, self.room, self.px, self.py)

        def _cur_bonus() -> list[dict]:
            return self._bonus_encounters.get(self.map_world_num, [])

        option_map = {_action_key(opt): opt for opt in world_options}
        if not custom_active or self.map_id == 'overworld':
            option_map['map'] = _MAP_SENTINEL

        pad_rects: list[tuple[pg.Rect, str]] = []
        hover_key: str | None = None

        def _handle_pad_trigger(key: str):
            if key == 'map':
                self._show_overworld_map(ui, option_map, self.map_world_num, custom_active, world_obj=world_obj)
                self._last_pad_key = 'map'
                ui.set_viewport_drawer(_draw_hub)
                return None
            if custom_active:
                self._save_pc_map_state(pc, self.map_world_num, self.map_id, self.room, self.px, self.py)
            return option_map.get(key)

        def _draw_hub(screen: pg.Surface, vp: pg.Rect) -> None:
            nonlocal pad_rects
            self._door_rects.clear()
            self._warp_rects.clear()
            if custom_active:
                pad_rects = self._render_custom_room(
                    screen, vp, self.room, option_map, hover_key=hover_key,
                    progress=progress, encounters=_cur_bonus(),
                )
            else:
                pad_rects = self._render_room(screen, vp, self.room, option_map, hover_key=hover_key)
            self._active_pad_rects = list(pad_rects)

        ui.set_viewport_drawer(_draw_hub)
        ui.present(force=True)
        last_t = time.perf_counter()

        try:
            while True:
                now = time.perf_counter()
                dt = min(0.05, now - last_t)
                last_t = now

                mouse_pos = pg.mouse.get_pos()
                hover_key = None
                for pr, key in pad_rects:
                    if pr.collidepoint(mouse_pos):
                        hover_key = key
                        break

                for ev in ui.poll_events():
                    if ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1:
                        opened_map = False
                        for pr, key in pad_rects:
                            if pr.collidepoint(ev.pos) and key in option_map:
                                res = _handle_pad_trigger(key)
                                if res is not None:
                                    return res
                                last_t = time.perf_counter()
                                opened_map = True
                                break
                        if opened_map:
                            continue
                        if custom_active:
                            for sr, enc in list(self._active_enc_rects):
                                if sr.collidepoint(ev.pos):
                                    self._save_pc_map_state(pc, self.map_world_num, self.map_id, self.room, self.px, self.py)
                                    return _BonusEncounterAction(self, enc)
                        warped = False
                        for wr, wp in self._warp_rects:
                            if wr.collidepoint(ev.pos) and wp.get('target'):
                                if self._warp_transition(ui, option_map, wp['target'], progress=progress, encounters=_cur_bonus()):
                                    self._mark_visited(self.map_world_num, self.map_id, self.room, world_obj)
                                    self._save_pc_map_state(pc, self.map_world_num, self.map_id, self.room, self.px, self.py)
                                    ui.set_viewport_drawer(_draw_hub)
                                    last_t = time.perf_counter()
                                    warped = True
                                break
                        if warped:
                            continue
                        for door in self._door_rects:
                            dr, target_room = door[0], door[1]
                            ddx = door[2]
                            ddy = door[3] if len(door) > 3 else 0
                            if dr.collidepoint(ev.pos):
                                self._slide_transition(ui, option_map, target_room, ddx, ddy, progress=progress, encounters=_cur_bonus())
                                self._mark_visited(self.map_world_num, self.map_id if custom_active else 'overworld', self.room, world_obj)
                                if custom_active:
                                    self._save_pc_map_state(pc, self.map_world_num, self.map_id, self.room, self.px, self.py)
                                ui.set_viewport_drawer(_draw_hub)
                                last_t = time.perf_counter()
                                break
                    elif ev.type == pg.KEYDOWN:
                        if ev.key == pg.K_m:
                            from actions import get_list_option
                            ui.set_viewport_drawer(None)
                            return get_list_option(world_options)
                        if ev.key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                            p_rect = self._current_player_hit_rect(ui, custom_active)
                            if custom_active:
                                for sr, enc in list(self._active_enc_rects):
                                    if p_rect.colliderect(sr.inflate(16, 16)):
                                        self._save_pc_map_state(pc, self.map_world_num, self.map_id, self.room, self.px, self.py)
                                        return _BonusEncounterAction(self, enc)
                            for pr, key in pad_rects:
                                if p_rect.colliderect(pr.inflate(16, 16)) and key in option_map:
                                    res = _handle_pad_trigger(key)
                                    if res is not None:
                                        return res
                                    last_t = time.perf_counter()
                                    break

                if self._step_hub_movement(ui, dt, custom_active, option_map, world_obj=world_obj, progress=progress, encounters=_cur_bonus()):
                    ui.set_viewport_drawer(_draw_hub)
                    last_t = time.perf_counter()
                    continue

                # Step-onto-pad trigger (with anti-reentry latch until player steps off)
                p_rect = self._current_player_hit_rect(ui, custom_active)
                if custom_active:
                    touching_eid = None
                    for sr, enc in list(self._active_enc_rects):
                        if p_rect.colliderect(sr):
                            touching_eid = enc['eid']
                            if enc['eid'] != self._enc_latch:
                                self._save_pc_map_state(pc, self.map_world_num, self.map_id, self.room, self.px, self.py)
                                return _BonusEncounterAction(self, enc)
                            break
                    if touching_eid is None:
                        self._enc_latch = None
                touching_key = None
                for pr, key in pad_rects:
                    if p_rect.colliderect(pr):
                        touching_key = key
                        break
                if touching_key != self._last_pad_key:
                    self._last_pad_key = touching_key
                    if touching_key and touching_key in option_map:
                        res = _handle_pad_trigger(touching_key)
                        if res is not None:
                            return res
                        last_t = time.perf_counter()
                        continue

                # Step-onto-warp trigger (with anti-reentry latch until player steps off)
                if custom_active:
                    cur_tx = max(0, min(VIRT_COLS - 1, int(self.px * VIRT_COLS)))
                    cur_ty = max(0, min(VIRT_ROWS - 1, int(self.py * VIRT_ROWS)))
                    cur_pos_key = (self.map_world_num, self.map_id, self.room, cur_tx, cur_ty)
                    if self._warp_latch and self._warp_latch != cur_pos_key:
                        self._warp_latch = None
                    if self._warp_latch is None:
                        room_warps = self._custom_world['rooms'][self.room].get('warps', [])
                        hit_wp = next((w for w in room_warps if w.get('target') and w['x'] == cur_tx and w['y'] == cur_ty), None)
                        if hit_wp and self._warp_transition(ui, option_map, hit_wp['target'], progress=progress, encounters=_cur_bonus()):
                            self._mark_visited(self.map_world_num, self.map_id, self.room, world_obj)
                            self._save_pc_map_state(pc, self.map_world_num, self.map_id, self.room, self.px, self.py)
                            ui.set_viewport_drawer(_draw_hub)
                            last_t = time.perf_counter()
                            continue

                ui.present(force=True)
                ui.clock.tick(60)
        finally:
            self._active_enc_rects.clear()
            ui.set_viewport_drawer(None)
