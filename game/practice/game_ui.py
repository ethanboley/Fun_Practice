
from collections import deque
import sys
import time
import pygame as pg


DEFAULT_WIDTH = 960
DEFAULT_HEIGHT = 760
MIN_WIDTH = 800
MIN_HEIGHT = 640
HUD_HEIGHT = 74

# Palette (dark console box + slate HUD + Zelda-inspired viewport frame)
BG_WINDOW = (18, 22, 32)
BG_HUD = (24, 30, 44)
BORDER_HUD = (64, 78, 106)
BG_STAGE = (22, 28, 38)
BORDER_STAGE = (52, 66, 92)
BG_TERM = (12, 16, 24)
BORDER_TERM = (66, 82, 114)

TEXT_MAIN = (232, 238, 246)
TEXT_MUTED = (146, 160, 184)
TEXT_GOLD = (246, 206, 90)
TEXT_CYAN = (104, 198, 242)
TEXT_GREEN = (76, 204, 128)
TEXT_MAGENTA = (176, 134, 242)
BAR_TRACK = (34, 42, 58)
ROW_HOVER = (34, 46, 68)
ROW_SELECTED = (48, 72, 110)


class GameExit(Exception):
    """Raised when the user closes the game window cleanly."""


def health_color(percent: float) -> tuple[int, int, int]:
    """Return the RGB health bar color matching actions.display_health."""
    if 50 < percent <= 100:
        return (0, 160, 10)
    if 25 < percent <= 50:
        return (255, 200, 0)
    if 10 < percent <= 25:
        return (255, 90, 0)
    if 0 < percent <= 10:
        return (175, 0, 30)
    return (60, 0, 180)


def _load_mono_font(size: int) -> pg.font.Font:
    """Load a crisp monospace font with reliable fallbacks."""
    for name in ('consolas', 'cascadiamono', 'dejavusansmono', 'couriernew'):
        path = pg.font.match_font(name)
        if path:
            return pg.font.Font(path, size)
    return pg.font.SysFont('monospace', size) or pg.font.Font(None, size)


def _load_ui_font(size: int, bold: bool = False) -> pg.font.Font:
    """Load the HUD / viewport UI font with safe fallback."""
    path = pg.font.match_font('segoeui', bold=bold)
    if path:
        return pg.font.Font(path, size)
    return pg.font.SysFont('sans', size, bold=bold) or pg.font.Font(None, size)


class TerminalBox:
    """Dark console-styled Pygame widget for dprint, dinput, and choices."""

    def __init__(self, rect: pg.Rect, font_size: int = 15):
        self.rect = pg.Rect(rect)
        self.font_size = font_size
        self.font = _load_mono_font(font_size)
        self.small_font = _load_ui_font(12, bold=True)
        self.char_w, self.line_h = self._measure_font()
        self.pad_x = 14
        self.pad_y = 10

        self._glyph_cache: dict[tuple[str, tuple[int, int, int]], pg.Surface] = {}
        self.lines: deque[dict] = deque(maxlen=400)
        self.scroll_offset = 0

        # Interactive prompt state
        self.waiting_continue = False
        self.input_active = False
        self.input_buffer = ''
        self.input_cursor = 0
        self.option_rows: list[tuple[int, str]] = []
        self.option_rects: list[tuple[pg.Rect, int, int]] = []
        self.option_hover_idx: int | None = None
        self.option_focus_idx: int = 0
        self.option_scroll: int = 0

        self.max_cols = 80
        self.visible_rows = 10
        self.resize(self.rect)

    def _measure_font(self) -> tuple[int, int]:
        w = max(7, self.font.size('M')[0])
        h = max(16, self.font.get_linesize() + 2)
        return w, h

    def resize(self, rect: pg.Rect) -> None:
        self.rect = pg.Rect(rect)
        inner_w = max(120, self.rect.width - (self.pad_x * 2))
        inner_h = max(40, self.rect.height - (self.pad_y * 2))
        self.max_cols = max(32, inner_w // self.char_w)
        self.visible_rows = max(3, inner_h // self.line_h)

    def _ensure_text_line(self) -> dict:
        if not self.lines or self.lines[-1]['kind'] != 'text':
            self.lines.append({'kind': 'text', 'spans': [], 'col': 0, 'surf': None})
        return self.lines[-1]

    def _new_line(self) -> None:
        self.lines.append({'kind': 'text', 'spans': [], 'col': 0, 'surf': None})
        self.scroll_offset = 0

    def write_char(self, ch: str, color: tuple[int, int, int] = TEXT_MAIN) -> None:
        """Append one character (handling newlines and soft column bounds)."""
        self.scroll_offset = 0
        if ch == '\r':
            return
        if ch == '\t':
            for sp in '    ':
                self.write_char(sp, color)
            return
        if ch == '\n':
            self._ensure_text_line()
            self._new_line()
            return
        line = self._ensure_text_line()
        if line['col'] >= self.max_cols:
            self._new_line()
            line = self.lines[-1]
        spans = line['spans']
        if spans and spans[-1][1] == color:
            spans[-1][0] += ch
        else:
            spans.append([ch, color])
        line['col'] += 1
        line['surf'] = None

    def write_text(self, text: str, color: tuple[int, int, int] = TEXT_MAIN) -> None:
        """Write an entire string immediately into the terminal buffer."""
        for ch in text.replace('\r\n', '\n'):
            self.write_char(ch, color)

    def write_health_bar(self, name: str, hp: int, maxhp: int) -> None:
        """Append a color-coded health bar entry into the terminal log."""
        self.scroll_offset = 0
        if self.lines and self.lines[-1]['kind'] == 'text' and self.lines[-1]['col'] == 0:
            self.lines.pop()
        pct = (hp / maxhp) * 100 if maxhp > 0 else 0.0
        self.lines.append({
            'kind': 'health',
            'name': str(name),
            'hp': hp,
            'maxhp': maxhp,
            'pct': pct,
            'color': health_color(pct),
        })
        self._new_line()

    def scroll(self, delta_rows: int) -> None:
        max_scroll = max(0, len(self.lines) - self.visible_rows)
        self.scroll_offset = max(0, min(max_scroll, self.scroll_offset + delta_rows))

    def option_window_size(self) -> int:
        return max(2, self.visible_rows - 2)

    def scroll_options(self, delta_rows: int) -> None:
        win = self.option_window_size()
        max_scroll = max(0, len(self.option_rows) - win)
        self.option_scroll = max(0, min(max_scroll, self.option_scroll + delta_rows))

    def ensure_option_visible(self) -> None:
        win = self.option_window_size()
        if self.option_focus_idx < self.option_scroll:
            self.option_scroll = self.option_focus_idx
        elif self.option_focus_idx >= self.option_scroll + win:
            self.option_scroll = self.option_focus_idx - win + 1
        self.scroll_options(0)

    def _glyph(self, ch: str, color: tuple[int, int, int]) -> pg.Surface:
        key = (ch, color)
        surf = self._glyph_cache.get(key)
        if surf is None:
            try:
                surf = self.font.render(ch, True, color)
            except pg.error:
                surf = self.font.render('?', True, color)
            self._glyph_cache[key] = surf
        return surf

    def _render_text_line(self, line: dict) -> pg.Surface:
        cached = line.get('surf')
        if cached is not None:
            return cached
        width = max(1, line['col'] * self.char_w + 4)
        surf = pg.Surface((width, self.line_h), pg.SRCALPHA)
        x = 0
        for segment, color in line['spans']:
            for ch in segment:
                if ch != ' ':
                    surf.blit(self._glyph(ch, color), (x, 0))
                x += self.char_w
        line['surf'] = surf
        return surf

    def _draw_health_entry(self, surface: pg.Surface, entry: dict, x: int, y: int) -> None:
        bar_w = min(280, max(120, (self.max_cols * self.char_w) // 2))
        bar_h = max(10, self.line_h - 6)
        bar_y = y + (self.line_h - bar_h) // 2
        pg.draw.rect(surface, BAR_TRACK, (x, bar_y, bar_w, bar_h), border_radius=3)
        fill_ratio = max(0.0, min(1.0, entry['pct'] / 100.0))
        fill_w = int(bar_w * fill_ratio)
        if fill_w > 0:
            pg.draw.rect(surface, entry['color'], (x, bar_y, fill_w, bar_h), border_radius=3)
        pg.draw.rect(surface, BORDER_TERM, (x, bar_y, bar_w, bar_h), width=1, border_radius=3)
        label = f"{entry['hp']}/{entry['maxhp']}   {entry['name']}"
        lbl_surf = self.font.render(label, True, TEXT_MAIN)
        surface.blit(lbl_surf, (x + bar_w + 12, y))

    def draw(self, surface: pg.Surface) -> None:
        pg.draw.rect(surface, BG_TERM, self.rect, border_radius=8)
        pg.draw.rect(surface, BORDER_TERM, self.rect, width=2, border_radius=8)

        clip_prev = surface.get_clip()
        inner = self.rect.inflate(-self.pad_x * 2, -self.pad_y * 2)
        surface.set_clip(inner)

        # Leave bottom rows for interactive options when a choice menu is active
        opt_count = len(self.option_rows)
        win_rows = self.option_window_size()
        shown_count = min(opt_count, win_rows) if opt_count else 0
        reserved_rows = (shown_count + 1) if shown_count else 0
        log_rows = max(1, self.visible_rows - reserved_rows)

        total = len(self.lines)
        end_idx = max(0, total - self.scroll_offset)
        start_idx = max(0, end_idx - log_rows)
        visible_slice = list(self.lines)[start_idx:end_idx]

        # Ensure enough space for the active line + cursor
        x0 = inner.x
        y = inner.y
        for idx, entry in enumerate(visible_slice):
            is_last_line = (start_idx + idx == total - 1) and (self.scroll_offset == 0)
            if entry['kind'] == 'health':
                self._draw_health_entry(surface, entry, x0, y)
            else:
                line_surf = self._render_text_line(entry)
                surface.blit(line_surf, (x0, y))
                if is_last_line and self.input_active:
                    self._draw_input_tail(surface, x0 + entry['col'] * self.char_w, y)
            y += self.line_h

        # Draw scrollable clickable option rows inside the bottom of the terminal box
        self.option_rects.clear()
        if shown_count:
            max_opt_scroll = max(0, opt_count - shown_count)
            self.option_scroll = max(0, min(max_opt_scroll, self.option_scroll))
            opt_y = inner.bottom - (shown_count * self.line_h)
            opt_slice = self.option_rows[self.option_scroll:self.option_scroll + shown_count]
            for local_idx, (num, label) in enumerate(opt_slice):
                actual_idx = self.option_scroll + local_idx
                row_rect = pg.Rect(inner.x, opt_y, inner.width, self.line_h)
                if actual_idx == self.option_focus_idx:
                    pg.draw.rect(surface, ROW_SELECTED, row_rect, border_radius=4)
                elif actual_idx == self.option_hover_idx:
                    pg.draw.rect(surface, ROW_HOVER, row_rect, border_radius=4)
                txt_color = TEXT_GOLD if actual_idx == self.option_focus_idx else TEXT_MAIN
                row_text = f" {num}: {label}"
                surface.blit(self.font.render(row_text, True, txt_color), (inner.x + 2, opt_y))
                self.option_rects.append((row_rect, actual_idx, num))
                opt_y += self.line_h

        surface.set_clip(clip_prev)

        # Blinking continue prompt badge or scroll indicator
        if self.waiting_continue and int(time.perf_counter() * 2.2) % 2 == 0:
            badge = self.small_font.render('[Enter / Click]', True, TEXT_GOLD)
            bx = self.rect.right - badge.get_width() - 14
            by = self.rect.bottom - badge.get_height() - 8
            surface.blit(badge, (bx, by))
        elif opt_count > shown_count and shown_count > 0:
            opt_info = f'Options {self.option_scroll + 1}-{self.option_scroll + shown_count} of {opt_count}  [Up/Down/Wheel]'
            sb = self.small_font.render(opt_info, True, TEXT_CYAN)
            surface.blit(sb, (self.rect.right - sb.get_width() - 14, self.rect.y + 8))
        elif self.scroll_offset > 0:
            sb = self.small_font.render(f'Scroll +{self.scroll_offset}', True, TEXT_CYAN)
            surface.blit(sb, (self.rect.right - sb.get_width() - 14, self.rect.y + 8))

    def _draw_input_tail(self, surface: pg.Surface, x: int, y: int) -> None:
        buf = self.input_buffer
        if buf:
            buf_surf = self.font.render(buf, True, TEXT_CYAN)
            surface.blit(buf_surf, (x, y))
        if int(time.perf_counter() * 2.2) % 2 == 0:
            cx = x + (self.input_cursor * self.char_w)
            pg.draw.rect(surface, TEXT_GOLD, (cx, y + 2, max(2, self.char_w // 4), self.line_h - 4))


class HUDStrip:
    """Top live status bar reflecting world, progress, location, level, XP, HP, magic, col."""

    def __init__(self, rect: pg.Rect):
        self.rect = pg.Rect(rect)
        self.font_bold = _load_ui_font(14, bold=True)
        self.font_reg = _load_ui_font(13, bold=False)
        self.font_small = _load_ui_font(12, bold=True)

    def resize(self, rect: pg.Rect) -> None:
        self.rect = pg.Rect(rect)

    def _draw_bar(self, surface: pg.Surface, rect: pg.Rect, label: str,
                  val: int, max_val: int, fill_color: tuple[int, int, int]) -> None:
        pg.draw.rect(surface, BAR_TRACK, rect, border_radius=5)
        ratio = max(0.0, min(1.0, val / max_val)) if max_val > 0 else 0.0
        fill_w = int(rect.width * ratio)
        if fill_w > 0:
            pg.draw.rect(surface, fill_color, (rect.x, rect.y, fill_w, rect.height), border_radius=5)
        pg.draw.rect(surface, BORDER_HUD, rect, width=1, border_radius=5)
        txt = self.font_small.render(f"{label} {val}/{max_val}", True, TEXT_MAIN)
        tx = rect.x + (rect.width - txt.get_width()) // 2
        ty = rect.y + (rect.height - txt.get_height()) // 2
        surface.blit(txt, (tx, ty))

    def draw(self, surface: pg.Surface, player, world, xp_thresholds: dict | None) -> None:
        pg.draw.rect(surface, BG_HUD, self.rect)
        pg.draw.line(surface, BORDER_HUD, (0, self.rect.bottom - 1),
                     (self.rect.right, self.rect.bottom - 1), 2)

        if player is None:
            msg = self.font_bold.render("Adventurer Setup  |  Follow prompts in the terminal box below", True, TEXT_MUTED)
            surface.blit(msg, (18, self.rect.y + 24))
            return

        w_num = getattr(world, 'number', getattr(player, 'world', 1))
        w_name = getattr(world, 'name', 'Mainenkedren')
        prog = getattr(player, 'progress', 0)
        loc = getattr(player, 'location', '1-1')
        col_val = getattr(player, 'col', 0)

        # Row 1: Identity, World & Progress code, Location, Col
        row1_y = self.rect.y + 9
        name_s = self.font_bold.render(f"{player.name}", True, TEXT_MAIN)
        world_s = self.font_reg.render(f"World {w_num}: {w_name}  ({prog}/32-{w_num})", True, TEXT_CYAN)
        loc_s = self.font_reg.render(f"Loc: {loc}", True, TEXT_MUTED)
        col_s = self.font_bold.render(f"{col_val} Col", True, TEXT_GOLD)

        surface.blit(name_s, (16, row1_y))
        surface.blit(world_s, (max(150, self.rect.width // 4), row1_y + 1))
        surface.blit(loc_s, (max(440, (self.rect.width * 2) // 3 - 40), row1_y + 1))
        surface.blit(col_s, (self.rect.right - col_s.get_width() - 18, row1_y))

        # Row 2: Level + XP Bar | HP Bar | Magic Bar
        row2_y = self.rect.y + 38
        lv_s = self.font_bold.render(f"Lv {player.level}", True, TEXT_GOLD)
        surface.blit(lv_s, (16, row2_y + 2))

        x_start = 16 + lv_s.get_width() + 12
        avail_w = max(300, self.rect.width - x_start - 18)
        gap = 12
        bar_w = (avail_w - (gap * 2)) // 3
        bar_h = 22

        next_xp = xp_thresholds.get(player.level, player.xp) if xp_thresholds else player.xp
        hp_pct = (player.hp / player.maxhp) * 100 if player.maxhp > 0 else 0
        mag = getattr(player, 'mag', 0)
        maxmag = getattr(player, 'maxmag', 0)

        self._draw_bar(surface, pg.Rect(x_start, row2_y, bar_w, bar_h),
                       "XP", player.xp, max(1, next_xp), TEXT_GREEN)
        self._draw_bar(surface, pg.Rect(x_start + bar_w + gap, row2_y, bar_w, bar_h),
                       "HP", player.hp, max(1, player.maxhp), health_color(hp_pct))
        self._draw_bar(surface, pg.Rect(x_start + (bar_w + gap) * 2, row2_y, bar_w, bar_h),
                       "MAG", mag, max(1, maxmag), TEXT_MAGENTA)


class StdoutTee:
    """Mirrors stray print() output into TerminalBox while preserving real stdout."""

    def __init__(self, real_stdout, ui: 'GameWindow'):
        self.real_stdout = real_stdout
        self.ui = ui
        self.bypass = False

    def write(self, data: str) -> int:
        if self.real_stdout:
            self.real_stdout.write(data)
        if not self.bypass and data and self.ui.is_ready():
            self.ui.terminal.write_text(data, TEXT_MUTED)
        return len(data)

    def flush(self) -> None:
        if self.real_stdout:
            self.real_stdout.flush()


class GameWindow:
    """Persistent resizable Pygame window hosting HUD, Viewport, and TerminalBox."""

    def __init__(self, width: int = DEFAULT_WIDTH, height: int = DEFAULT_HEIGHT):
        if not pg.get_init():
            pg.init()
        if not pg.display.get_init():
            pg.display.init()
        if not pg.font.get_init():
            pg.font.init()

        self.width = max(MIN_WIDTH, width)
        self.height = max(MIN_HEIGHT, height)
        self.screen = pg.display.set_mode((self.width, self.height), pg.RESIZABLE)
        pg.display.set_caption("Mainenkedren")
        pg.key.set_repeat(380, 35)

        self.clock = pg.time.Clock()
        self.player = None
        self.world = None
        self.xp_thresholds = None

        self.hud = HUDStrip(pg.Rect(0, 0, self.width, HUD_HEIGHT))
        self.terminal = TerminalBox(pg.Rect(0, 0, self.width, 240))
        self.viewport_rect = pg.Rect(0, 0, self.width, 400)
        self.stage_font_title = _load_ui_font(20, bold=True)
        self.stage_font_body = _load_ui_font(14, bold=False)
        self.recalculate_layout()

        self._stdout_tee: StdoutTee | None = None
        self._last_present = 0.0
        self._pending_events: list[pg.event.Event] = []
        self.viewport_drawer = None

    def is_ready(self) -> bool:
        return pg.display.get_init() and pg.display.get_surface() is not None

    def ensure_display(self) -> None:
        """Restore the persistent resizable window if a legacy popup replaced or closed it."""
        surf = pg.display.get_surface()
        if not pg.display.get_init() or surf is None or surf.get_size() != (self.width, self.height):
            if not pg.display.get_init():
                pg.display.init()
            if not pg.font.get_init():
                pg.font.init()
            self.screen = pg.display.set_mode((self.width, self.height), pg.RESIZABLE)
            pg.display.set_caption("Mainenkedren")
            self.terminal.font = _load_mono_font(self.terminal.font_size)
            self.terminal.small_font = _load_ui_font(12, bold=True)
            self.terminal._glyph_cache.clear()
            for entry in self.terminal.lines:
                if entry['kind'] == 'text':
                    entry['surf'] = None
            self.recalculate_layout()

    def recalculate_layout(self) -> None:
        w = max(MIN_WIDTH, self.width)
        h = max(MIN_HEIGHT, self.height)
        term_h = max(185, min(280, int(h * 0.29)))
        margin = 10
        vp_y = HUD_HEIGHT + margin
        vp_h = max(210, h - HUD_HEIGHT - term_h - (margin * 3))
        term_y = vp_y + vp_h + margin

        self.hud.resize(pg.Rect(0, 0, w, HUD_HEIGHT))
        self.viewport_rect = pg.Rect(margin, vp_y, w - margin * 2, vp_h)
        self.terminal.resize(pg.Rect(margin, term_y, w - margin * 2, h - term_y - margin))

    def install_stdout_tee(self) -> None:
        if self._stdout_tee is None:
            self._stdout_tee = StdoutTee(sys.stdout, self)
            sys.stdout = self._stdout_tee

    def uninstall_stdout_tee(self) -> None:
        if self._stdout_tee is not None and sys.stdout is self._stdout_tee:
            sys.stdout = self._stdout_tee.real_stdout
            self._stdout_tee = None

    def bind_context(self, player=None, world=None, xp_thresholds=None) -> None:
        if player is not None:
            self.player = player
        if world is not None:
            self.world = world
        if xp_thresholds is not None:
            self.xp_thresholds = xp_thresholds

    def set_viewport_drawer(self, drawer) -> None:
        """Set or clear a custom renderer callable(screen, viewport_rect)."""
        self.viewport_drawer = drawer

    @staticmethod
    def fit_rect(src_w: int, src_h: int, dst: pg.Rect) -> pg.Rect:
        """Compute an aspect-preserving centered rect inside *dst*."""
        scale = min(dst.width / max(1, src_w), dst.height / max(1, src_h))
        w = max(1, int(src_w * scale))
        h = max(1, int(src_h * scale))
        return pg.Rect(dst.x + (dst.width - w) // 2,
                       dst.y + (dst.height - h) // 2, w, h)

    @staticmethod
    def map_point(pos: tuple[int, int], dst: pg.Rect,
                  src_size: tuple[int, int]) -> tuple[int, int]:
        """Map a window coordinate inside *dst* back to source surface coordinates."""
        sx = (pos[0] - dst.x) * (src_size[0] / max(1, dst.width))
        sy = (pos[1] - dst.y) * (src_size[1] / max(1, dst.height))
        return int(sx), int(sy)

    def requeue_events(self, events: list[pg.event.Event]) -> None:
        """Preserve non-skip input events for the next prompt or listener."""
        if events:
            self._pending_events.extend(events)

    def poll_events(self) -> list[pg.event.Event]:
        """Pump Pygame events, handling quit, resize, and terminal scroll."""
        self.ensure_display()
        batch = self._pending_events + pg.event.get()
        self._pending_events.clear()
        remaining = []
        for event in batch:
            if event.type == pg.QUIT:
                raise GameExit()
            if event.type == pg.VIDEORESIZE:
                self.width, self.height = event.w, event.h
                self.recalculate_layout()
                continue
            if event.type == getattr(pg, 'WINDOWSIZECHANGED', -1):
                self.width, self.height = event.x, event.y
                self.recalculate_layout()
                continue
            if event.type == pg.MOUSEWHEEL and self.terminal.rect.collidepoint(pg.mouse.get_pos()):
                if self.terminal.option_rows:
                    self.terminal.scroll_options(-event.y * 2)
                else:
                    self.terminal.scroll(event.y * 2)
                continue
            remaining.append(event)
        return remaining

    def _draw_placeholder_viewport(self) -> None:
        pg.draw.rect(self.screen, BG_STAGE, self.viewport_rect, border_radius=8)
        pg.draw.rect(self.screen, BORDER_STAGE, self.viewport_rect, width=2, border_radius=8)

        cx = self.viewport_rect.x + 24
        cy = self.viewport_rect.y + 20
        title = "Mainenkedren  —  Overworld Stage"
        if self.world is not None:
            title = f"World {self.world.number}: {self.world.name}"
        self.screen.blit(self.stage_font_title.render(title, True, TEXT_MAIN), (cx, cy))

        if self.player is not None:
            loc = getattr(self.player, 'location', '1-1')
            prog = getattr(self.player, 'progress', 0)
            sub = f"Location: {loc}   |   Story Progress: {prog}/32   |   Auto-Battle: {'ON' if getattr(self.player, 'auto_battle', False) else 'OFF'}"
            self.screen.blit(self.stage_font_body.render(sub, True, TEXT_CYAN), (cx, cy + 32))

            allies = getattr(self.player, 'allies', [])
            if allies:
                ay = cy + 72
                self.screen.blit(self.stage_font_body.render("Active Allies:", True, TEXT_GOLD), (cx, ay))
                for i, ally in enumerate(allies):
                    pct = (ally.hp / ally.maxhp) * 100 if ally.maxhp > 0 else 0
                    txt = f"• {ally.name}: {ally.hp}/{ally.maxhp} HP"
                    self.screen.blit(self.stage_font_body.render(txt, True, health_color(pct)), (cx + 12, ay + 24 + i * 22))
        else:
            info = "Create a new adventurer or load an existing save in the terminal box below."
            self.screen.blit(self.stage_font_body.render(info, True, TEXT_MUTED), (cx, cy + 34))

        hint = "[Enter / Space / Click] Skip or Continue   |   [Mouse Wheel] Scroll Log   |   [Drag Edges] Resize Window"
        hint_s = self.stage_font_body.render(hint, True, TEXT_MUTED)
        self.screen.blit(hint_s, (cx, self.viewport_rect.bottom - 30))

    def present(self, force: bool = False) -> None:
        now = time.perf_counter()
        if not force and (now - self._last_present) < (1.0 / 60.0):
            return
        self.ensure_display()
        self.screen.fill(BG_WINDOW)
        self.hud.draw(self.screen, self.player, self.world, self.xp_thresholds)
        if self.viewport_drawer is not None:
            pg.draw.rect(self.screen, BG_STAGE, self.viewport_rect, border_radius=8)
            self.viewport_drawer(self.screen, self.viewport_rect)
            pg.draw.rect(self.screen, BORDER_STAGE, self.viewport_rect, width=2, border_radius=8)
        else:
            self._draw_placeholder_viewport()
        self.terminal.draw(self.screen)
        pg.display.flip()
        self._last_present = now

    def wait(self, seconds: float) -> None:
        """Pause responsively while keeping the Pygame window redrawing and ignoring stray Return/clicks."""
        end_t = time.perf_counter() + max(0.0, seconds)
        while time.perf_counter() < end_t:
            unhandled = []
            for ev in self.poll_events():
                is_skip = (
                    (ev.type == pg.KEYDOWN and ev.key in (pg.K_RETURN, pg.K_KP_ENTER))
                    or (ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1 and self.terminal.rect.collidepoint(ev.pos))
                )
                if not is_skip and ev.type in (pg.KEYDOWN, pg.MOUSEBUTTONDOWN):
                    unhandled.append(ev)
            self.requeue_events(unhandled)
            self.present()
            self.clock.tick(60)

    def read_line(self, default: str = '') -> str:
        """Capture a line of text directly inside the dark terminal box."""
        self.terminal.input_active = True
        self.terminal.input_buffer = ''
        self.terminal.input_cursor = 0
        self.terminal._ensure_text_line()
        self.present(force=True)

        try:
            while True:
                for event in self.poll_events():
                    if event.type != pg.KEYDOWN:
                        continue
                    key = event.key
                    mods = event.mod
                    if key in (pg.K_RETURN, pg.K_KP_ENTER):
                        if getattr(event, 'repeat', 0):
                            continue
                        result = self.terminal.input_buffer
                        self.terminal.input_active = False
                        self.terminal.input_buffer = ''
                        self.terminal.input_cursor = 0
                        self.terminal.write_text(result + '\n', TEXT_CYAN)
                        self.present(force=True)
                        return result if result != '' else default
                    if key == pg.K_BACKSPACE:
                        if self.terminal.input_cursor > 0:
                            buf = self.terminal.input_buffer
                            c = self.terminal.input_cursor
                            if mods & pg.KMOD_CTRL:
                                cut = buf.rstrip(' ')[:c].rfind(' ') + 1
                                self.terminal.input_buffer = buf[:cut] + buf[c:]
                                self.terminal.input_cursor = cut
                            else:
                                self.terminal.input_buffer = buf[:c - 1] + buf[c:]
                                self.terminal.input_cursor -= 1
                    elif key == pg.K_DELETE:
                        buf = self.terminal.input_buffer
                        c = self.terminal.input_cursor
                        if c < len(buf):
                            self.terminal.input_buffer = buf[:c] + buf[c + 1:]
                    elif key == pg.K_LEFT:
                        self.terminal.input_cursor = max(0, self.terminal.input_cursor - 1)
                    elif key == pg.K_RIGHT:
                        self.terminal.input_cursor = min(len(self.terminal.input_buffer), self.terminal.input_cursor + 1)
                    elif key == pg.K_HOME:
                        self.terminal.input_cursor = 0
                    elif key == pg.K_END:
                        self.terminal.input_cursor = len(self.terminal.input_buffer)
                    elif key == pg.K_ESCAPE:
                        self.terminal.input_buffer = ''
                        self.terminal.input_cursor = 0
                    elif event.unicode and event.unicode.isprintable():
                        buf = self.terminal.input_buffer
                        c = self.terminal.input_cursor
                        self.terminal.input_buffer = buf[:c] + event.unicode + buf[c:]
                        self.terminal.input_cursor += 1

                self.present(force=True)
                self.clock.tick(60)
        finally:
            self.terminal.input_active = False

    def choose_option(self, items: list[tuple[int, str]], allow_enter_default: bool = True) -> int:
        """Let the player pick a numbered option via keys, arrows, or mouse click."""
        self.terminal.option_rows = items
        self.terminal.option_focus_idx = 0
        self.terminal.option_hover_idx = None
        self.terminal.option_scroll = 0
        self.terminal.scroll_offset = 0
        self.present(force=True)

        typed_digits = ''
        try:
            while True:
                mouse_pos = pg.mouse.get_pos()
                self.terminal.option_hover_idx = None
                for rect, actual_idx, _ in self.terminal.option_rects:
                    if rect.collidepoint(mouse_pos):
                        self.terminal.option_hover_idx = actual_idx
                        break

                for event in self.poll_events():
                    if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                        for rect, _, num in self.terminal.option_rects:
                            if rect.collidepoint(event.pos):
                                chosen_label = dict(items).get(num, '')
                                self.terminal.write_text(f"> {num}: {chosen_label}\n", TEXT_CYAN)
                                return num
                    elif event.type == pg.KEYDOWN:
                        if event.key in (pg.K_UP, pg.K_w):
                            self.terminal.option_focus_idx = (self.terminal.option_focus_idx - 1) % len(items)
                            self.terminal.ensure_option_visible()
                            typed_digits = ''
                        elif event.key in (pg.K_DOWN, pg.K_s):
                            self.terminal.option_focus_idx = (self.terminal.option_focus_idx + 1) % len(items)
                            self.terminal.ensure_option_visible()
                            typed_digits = ''
                        elif event.key == pg.K_PAGEUP:
                            step = self.terminal.option_window_size()
                            self.terminal.option_focus_idx = max(0, self.terminal.option_focus_idx - step)
                            self.terminal.ensure_option_visible()
                            typed_digits = ''
                        elif event.key == pg.K_PAGEDOWN:
                            step = self.terminal.option_window_size()
                            self.terminal.option_focus_idx = min(len(items) - 1, self.terminal.option_focus_idx + step)
                            self.terminal.ensure_option_visible()
                            typed_digits = ''
                        elif event.key == pg.K_HOME:
                            self.terminal.option_focus_idx = 0
                            self.terminal.ensure_option_visible()
                            typed_digits = ''
                        elif event.key == pg.K_END:
                            self.terminal.option_focus_idx = len(items) - 1
                            self.terminal.ensure_option_visible()
                            typed_digits = ''
                        elif event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                            if typed_digits.isdigit() and 1 <= int(typed_digits) <= len(items):
                                num = int(typed_digits)
                            elif allow_enter_default:
                                num = items[self.terminal.option_focus_idx][0]
                            else:
                                continue
                            chosen_label = dict(items).get(num, '')
                            self.terminal.write_text(f"> {num}: {chosen_label}\n", TEXT_CYAN)
                            return num
                        elif event.key == pg.K_BACKSPACE:
                            typed_digits = typed_digits[:-1]
                        elif event.unicode and event.unicode.isdigit():
                            typed_digits += event.unicode
                            val = int(typed_digits)
                            if 1 <= val <= len(items):
                                self.terminal.option_focus_idx = val - 1
                                self.terminal.ensure_option_visible()
                                # Instant pick if single digit cannot be prefix of larger option
                                if val * 10 > len(items):
                                    chosen_label = dict(items).get(val, '')
                                    self.terminal.write_text(f"> {val}: {chosen_label}\n", TEXT_CYAN)
                                    return val
                            else:
                                typed_digits = event.unicode if (event.unicode.isdigit() and 1 <= int(event.unicode) <= len(items)) else ''
                                if typed_digits:
                                    self.terminal.option_focus_idx = int(typed_digits) - 1
                                    self.terminal.ensure_option_visible()

                self.present(force=True)
                self.clock.tick(60)
        finally:
            self.terminal.option_rows = []
            self.terminal.option_rects = []
            self.terminal.option_hover_idx = None
            self.terminal.option_scroll = 0

    def shutdown(self) -> None:
        self.uninstall_stdout_tee()
        if pg.display.get_init():
            pg.display.quit()


_ACTIVE_UI: GameWindow | None = None


def init_ui(width: int = DEFAULT_WIDTH, height: int = DEFAULT_HEIGHT) -> GameWindow:
    """Create or return the singleton persistent Pygame GameWindow."""
    global _ACTIVE_UI
    if _ACTIVE_UI is None:
        _ACTIVE_UI = GameWindow(width, height)
    else:
        _ACTIVE_UI.ensure_display()
    _ACTIVE_UI.install_stdout_tee()
    _ACTIVE_UI.present(force=True)
    return _ACTIVE_UI


def get_ui() -> GameWindow | None:
    """Return the active GameWindow if initialized, else None."""
    return _ACTIVE_UI


def bind_ui_context(player=None, world=None, xp_thresholds=None) -> None:
    """Update live references displayed by the HUD and viewport."""
    if _ACTIVE_UI is not None:
        _ACTIVE_UI.bind_context(player=player, world=world, xp_thresholds=xp_thresholds)


def shutdown_ui() -> None:
    """Cleanly tear down the active GameWindow."""
    global _ACTIVE_UI
    if _ACTIVE_UI is not None:
        _ACTIVE_UI.shutdown()
        _ACTIVE_UI = None
