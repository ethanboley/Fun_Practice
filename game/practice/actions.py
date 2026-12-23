
import random
import time
import sys
try:
    import msvcrt
except ImportError:
    msvcrt = None
from math import ceil
import pygame as pg
try:
    import win32gui as wg
    import win32com.client as wcc
except ImportError:
    wg = None
    wcc = None
import os
import json
import re

from things_stuff import Skill, Spell, Spall
from game_ui import GameExit, bind_ui_context, get_ui, init_ui, shutdown_ui



def define_xp_thresholds():
    '''
    Calculates and returns a dictionary mapping level (1 to n) to XP thresholds.

    Returns:
        dict: Dictionary containing level-based XP thresholds.
    '''

    base_xp = 100
    xp_thresholds = {1:base_xp}  # Use a dictionary to store level-XP pairs

    for i in range(1, 104):  # Iterate from 1 to 104 (inclusive) for 104 levels
        thresh = round((base_xp * 1.25) + (100 + i))
        xp_thresholds[i + 1] = thresh  # Set level (i+1) as key, XP threshold as value
        base_xp = thresh

    return xp_thresholds


def choose_monster(player, monsters):
    worthies = [mon for mon in monsters if mon.level <= player.level]
    return random.choice(worthies)



def dprint(text: str | None = '', speed: float | None = 0.04,
           end: str | None = '\n', story: bool | None = False,
           dialog: tuple | None = None, wrap: bool = False) -> None:
    """
    Stream text character-by-character with dynamic timing tags and wrap.

    Routes output to the persistent Pygame TerminalBox when active, or
    falls back cleanly to sys.stdout when running headless in a console.

    ### Args:
        *text* (`str` | `None`): The text to render. Defaults to `''`.
        *speed* (`float` | `None`): Seconds per character (default `0.04`).
        *end* (`str` | `None`): Trailing string appended on completion.
        *story* (`bool` | `None`): Uses 0.05s pacing and waits at end.
        *dialog* (`tuple` | `None`): `(mid_sleep, end_sleep, end_str)`.
        *wrap* (`bool`): Word-wrap lines at box width (max 60 cols).

    ### Tags:
         - `[#]` wait `#` seconds        - `[w]` wait 1 second
         - `[s:#]` set speed to `#`      - `[s]` reset speed
         - `[p]` pause + newline         - `[r]` pause
         - `[n]` newline
    """
    end = '' if end is None else end
    ui = get_ui()
    gui = bool(ui and ui.is_ready())

    def _emit(ch: str) -> None:
        ui.terminal.write_char(ch) if gui else sys.stdout.write(ch)

    if not text:
        for ch in end:
            _emit(ch)
        gui and ui.present(force=True)
        return

    # Normalize newlines and collapse soft linebreaks when wrapping
    text = text.replace('\r\n', '\n')
    wrap and (text := re.sub(r'(?<!\n)\n(?!\n)', ' ', text))

    stops = {'.': .05, ',': .02, '\n': .0008, '"': .035, "'": .026,
             ';': .02, '?': .06, '!': .045, '(': .0005, ')': .005,
             '*': .0015, '-': .001}
    mid_sleep, end_sleep, dlg_end = dialog if dialog else (0, 0, end)
    if dialog:
        end = '' if dlg_end is None else dlg_end
        story = False

    base_spd = 0.05 if story else max(0.0, 0.04 if speed is None else speed)
    cur_spd = base_spd
    skip = False

    # Tokenize inline tags while splitting regular text into single chars
    tag_pat = re.compile(
        r'(\[(?:n|p|r|w|s|s:\d*\.?\d+|\d*\.?\d+)\])', re.IGNORECASE
    )
    tokens = [
        tok
        for part in tag_pat.split(text) if part
        for tok in (
            [{'type': 'tag', 'val': part}] if tag_pat.match(part)
            else [{'type': 'char', 'val': c} for c in part]
        )
    ]

    # Word-wrap pass bounded to 60 cols (or narrower if window shrunk)
    if wrap:
        col = 0
        limit = min(60, ui.terminal.max_cols) if gui else 60

        def _next_word_len(idx: int) -> int:
            n = 0
            for t in tokens[idx:]:
                if t['type'] == 'char' and t['val'] in (' ', '\n'):
                    break
                if t['type'] == 'tag' and t['val'].lower() in ('[n]', '[p]'):
                    break
                n += 1 if t['type'] == 'char' else 0
            return n

        i = 0
        while i < len(tokens):
            t = tokens[i]
            if t['type'] == 'tag' and t['val'].lower() in ('[n]', '[p]'):
                col = 0
            elif t['type'] == 'char':
                c = t['val']
                if c == '\n':
                    col = 0
                elif c == ' ':
                    if col == 0:
                        t['val'] = ''
                    elif col + 1 + _next_word_len(i + 1) > limit:
                        t['val'], col = '\n', 0
                    else:
                        col += 1
                elif c == '-':
                    col += 1
                    if col + _next_word_len(i + 1) > limit:
                        tokens.insert(i + 1, {'type': 'char', 'val': '\n'})
                else:
                    col += 1
            i += 1

    def _poll_skip() -> bool:
        if gui:
            unhandled = []
            skipped = False
            for ev in ui.poll_events():
                is_skip_key = (
                    ev.type == pg.KEYDOWN
                    and ev.key in (pg.K_RETURN, pg.K_KP_ENTER)
                    and not getattr(ev, 'repeat', 0)
                )
                is_skip_click = (
                    ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1
                    and ui.terminal.rect.collidepoint(ev.pos)
                )
                is_repeat_return = (
                    ev.type == pg.KEYDOWN
                    and ev.key in (pg.K_RETURN, pg.K_KP_ENTER)
                    and getattr(ev, 'repeat', 0)
                )
                if is_skip_key or is_skip_click:
                    skipped = True
                elif is_repeat_return:
                    # Drop held Return auto-repeats so they never bleed into future dprint calls
                    continue
                elif ev.type in (pg.KEYDOWN, pg.MOUSEBUTTONDOWN):
                    unhandled.append(ev)
            ui.requeue_events(unhandled)
            return skipped
        if not msvcrt:
            return False
        ch = msvcrt.getch() if msvcrt.kbhit() else b''
        ch in (b'\x00', b'\xe0') and msvcrt.kbhit() and msvcrt.getch()
        return ch in (b'\r', b'\n')

    def _wait_enter() -> None:
        if not gui:
            if msvcrt and sys.stdin and sys.stdin.isatty():
                while msvcrt.getch() not in (b'\r', b'\n'):
                    pass
            else:
                input()
            return
        ui.terminal.waiting_continue = True
        try:
            while True:
                for ev in ui.poll_events():
                    if ev.type == pg.KEYDOWN and ev.key in (
                        pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE
                    ):
                        return
                    if ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1:
                        return
                ui.present(force=True)
                ui.clock.tick(60)
        finally:
            ui.terminal.waiting_continue = False

    # Sub-millisecond budget keeps fast speeds (e.g. 0.0005s) accurate at 60Hz
    budget = 0.0
    last_t = time.perf_counter()

    def _consume_delay(delay: float) -> None:
        nonlocal skip, budget, last_t
        if skip or delay <= 0:
            last_t = time.perf_counter()
            return
        if not gui:
            time.sleep(delay)
            skip |= _poll_skip()
            last_t = time.perf_counter()
            return
        now = time.perf_counter()
        if (now - last_t) > 0.05:
            last_t = now
        budget -= delay
        while budget < 0 and not skip:
            ui.present()
            skip |= _poll_skip()
            if skip:
                break
            now = time.perf_counter()
            budget += now - last_t
            last_t = now
            if budget < -0.002:
                time.sleep(min(-budget, 0.006))

    # Main render loop
    for tok in tokens:
        if tok['type'] == 'tag':
            tag = tok['val'].lower()
            if tag == '[n]':
                _emit('\n')
            elif tag == '[p]':
                gui and not skip and ui.present(force=True)
                (not skip) and _wait_enter()
                _emit('\n')
                last_t, budget = time.perf_counter(), 0.0
            elif tag == '[r]':
                gui and not skip and ui.present(force=True)
                (not skip) and _wait_enter()
                last_t, budget = time.perf_counter(), 0.0
            elif tag == '[s]':
                cur_spd = base_spd
            elif tag == '[w]':
                _consume_delay(1.0)
            elif tag.startswith('[s:'):
                cur_spd = max(0.0, float(tag[3:-1]))
            else:
                _consume_delay(max(0.0, float(tag[1:-1])))
            continue

        c = tok['val']
        if not c:
            continue
        _emit(c)
        (not gui) and (not skip) and sys.stdout.flush()
        if not skip:
            delay = (
                mid_sleep + stops.get(c, 0) if dialog
                else (cur_spd if c != '\n' else 0.0)
            )
            _consume_delay(delay)
            gui and (skip := skip or _poll_skip())
        elif gui:
            ui.present()

    for ch in end:
        _emit(ch)
    gui and ui.present(force=True)
    if dialog and end_sleep > 0:
        _consume_delay(end_sleep)
    if story and not skip:
        _wait_enter()
        _emit('\n')
        gui and ui.present(force=True)


def dinput(prompt: str | None = '', default: str = '',
           speed: float = 0.0) -> str:
    """
    Read a line of user input from the Pygame TerminalBox when active, or
    fall back to Python's built-in input() in headless console mode.

    ### Args:
        *prompt* (`str` | `None`): Optional prompt shown before reading input.
        *default* (`str`): Fallback value returned when input is empty.
        *speed* (`float`): Character delay if *prompt* streams via dprint.

    ### Returns:
        `str`: The user's entered line, or *default* if submitted blank.
    """
    ui = get_ui()
    gui = bool(ui and ui.is_ready())

    if prompt:
        if speed > 0:
            dprint(prompt, speed=speed, end='')
        elif gui:
            ui.terminal.write_text(prompt)
            ui.present(force=True)
        else:
            sys.stdout.write(prompt)
            sys.stdout.flush()

    if gui:
        return ui.read_line(default=default)

    val = input()
    return val if val != '' else default



def display_health(player):
    maxhp = getattr(player, 'maxhp', getattr(player, 'hp', 1))
    ui = get_ui()
    if ui and ui.is_ready():
        ui.terminal.write_health_bar(player.name, player.hp, maxhp)
        ui.present(force=True)
        return

    percent = (player.hp / maxhp) * 100

    if 50 < percent <= 100:
        ansi_code = '\033[38;2;0;160;10m' # Green RGB:0,160,10
    elif 25 < percent <= 50:
        ansi_code = '\033[38;2;255;200;0m' # Yellow RGB:255,200,0
    elif 10 < percent <= 25:
        ansi_code = '\033[38;2;255;90;0m' # Orange RGB:255,90,0
    elif 0 < percent <= 10:
        ansi_code = '\033[38;2;175;0;30m' # Red RGB:160,0,30
    else:
        ansi_code = '\033[38;2;60;0;180m' # Blue RGB:60,0,180
    ansi_end = '\033[0m'

    bars_to_print = u'\u2588' * int(percent // 2)

    if percent % 2 == 0: # the percentage is even
        if percent > 0: # even and greater than 0
            fitting_end = ' ' * int(50 - (percent // 2)) + u'\u258f'
        elif percent > 100 or percent <= 0: # even and greater than 100
            fitting_end = ''
    else: # the percentage is odd
        if 0 < percent <= 100: # odd and between (0,100]
            fitting_end = u'\u258c' + ' ' * int((50 - (percent // 2)) - 1) + u'\u258f'
        elif percent < 0: # odd and below 0
            fitting_end = ''
        else: # odd and above 100
            fitting_end = u'\u258c'

    num_rep = f'{player.hp}/{player.maxhp}' # get the numeric representation of what is displayed
    
    print(ansi_code + bars_to_print + fitting_end + ansi_end, end='')
    print(f'{num_rep:>10}   {player.name}')


def get_validated_input(prompt, options):
    if not options:
        dprint('No options to choose from. ')
        return None

    dprint(prompt)
    ui = get_ui()
    if ui and ui.is_ready():
        items = []
        for i, option in enumerate(options, start=1):
            if isinstance(option, Skill):
                label = (f'{option.name}; cost: {option.cost}, '
                         f'cooldown: {option.cooldown}, power: {option.damage}')
            else:
                try:
                    label = option.name
                except AttributeError:
                    label = option[0].name
            items.append((i, label))
        return ui.choose_option(items, allow_enter_default=True)

    while True:
        for i, option in enumerate(options, start=1):
            if isinstance(option, Skill):
                print(f'{i}: {option.name}; cost: {option.cost}, cooldown: {option.cooldown}, power: {option.damage}')
            else:
                try:
                    print(f'{i}: {option.name}')
                except AttributeError:
                    option = option[0]
                    print(f'{i}: {option.name}')

        user_in = input('Enter the number: ').strip()
        
        if user_in == '':
            user_in = '1'  # Default to the first option
        
        if user_in.isdigit():
            user_int = int(user_in)
            if 1 <= user_int <= len(options):
                return user_int

# Usage Example for List of Options
def get_list_option(options):
    ans = get_validated_input('Choose an option:', options)
    if ans == None:
        print('No options available.' )
        return
    return options[ans - 1]

# Usage Example for Dictionary Options
def get_dict_option(options:dict):
    ans = get_list_option(list(options.keys()))
    if ans == None:
        return
    key = ans
    return key


def initialize_pygame(gui: bool = True):
    pg.init()
    pg.mixer.init()
    if gui:
        init_ui()
        dprint('Press enter to start . . . ', speed=0.015, end='')
        dinput()
        return

    os.system('cls')
    input('Press enter to start . . . ')


def attack_timing_window(monster, player) -> int:
    '''
    Creates a Pygame window that simulates an attack timing challenge. Closes
    and returns with enter key or after closing the window.

    Args:
        monster: an Enemy or other object with ac and level attributes
        player: a Player object with acu and level attributes
    
    Returns:
        hit_v (int, between 0 and 1000 inclusive): A hit value representing how
        close the user came to hitting the target.
    '''

    # initialize starting values
    rail_size, hit_dc, speed, chances = monster.ac
    delta_level = max(0, player.level - monster.level)
    raw_bonus = 80 * (delta_level / (delta_level + 10))
    difficulty_mod = round(raw_bonus / 2) * 2

    # initialize fps to the passed speed value and the slider speed to 1
    fps = speed
    adjusted_speed = 1

    # decrease fps until it is between 120 and 240 doubling speed each time
    while fps > 240:
        fps //= 2
        adjusted_speed *= 2
    
    # set the true speed of the slider
    speed = round(adjusted_speed)

    # initialize the hit condition
    hit_v = 1000

    # Set logical bar canvas dimensions
    window_width = 1000
    window_height = 100

    # Panic timer
    passes = 0

    ui = get_ui()
    gui = bool(ui and ui.is_ready())

    if gui:
        prev_drawer = ui.viewport_drawer
        panel = pg.Surface((window_width, 160))
        chwnd = None
        window = None
    else:
        prev_drawer = None
        window = pg.display.set_mode((window_width, window_height))
        pg.display.set_caption(f'ATTACK!!! {chances - passes} chances remaining!')
        hwnd = pg.display.get_wm_info()['window']
        chwnd = wg.GetForegroundWindow() if wg else None
        if wcc and wg:
            shell = wcc.Dispatch('WScript.Shell')
            shell.SendKeys(' ')
            wg.SetForegroundWindow(hwnd)

    # Define colors
    BLACK = (80, 80, 80) # value to be used for testing
    BROWN = (150, 85, 60) # value to be used for testing
    WHITE = (200, 200, 200) # value to be used for testing
    PURPLE = (35, 0, 60)
    RED_ORANGE = (255, 55, 0)
    YELLOW_ORANGE = (255, 180, 0)
    GREEN = (0, 225, 50)
    YELLOW = (220, 255, 0)
    RED = (200, 0, 40)
    BLUE = (40, 100, 255)

    sub_factor = .65

    # Bar properties
    bar_length = rail_size if rail_size < window_width else 600
    bar_height = 20
    bar_x = (window_width - bar_length) // 2
    bar_y = (window_height - bar_height) // 2

    # Target area properties
    target_width = hit_dc + difficulty_mod
    if target_width + (ceil(target_width * sub_factor) * 2) > bar_length:
        target_width = 180
    target_x = bar_x + (bar_length - target_width) // 2
    target_y = bar_y - 5
    target_height = bar_height + 10

    # Sub-target areas properties'
    sub1_width = ceil(target_width * sub_factor) if 1 < ceil(target_width * sub_factor) <= (window_width - 10) else 2
    sub1_x = target_x - sub1_width
    sub1_y = bar_y - 3
    sub1_height = bar_height + 6
    
    sub2_width = ceil(target_width * sub_factor) if 1 < ceil(target_width * sub_factor) <= (window_width - 10) else 1
    sub2_x = target_x + target_width
    sub2_y = bar_y - 3
    sub2_height = bar_height + 6

    # slider properties
    slider_width = 2
    slider_height = 30
    slider_speed = speed if speed < target_width else target_width // 2

    # Initialize the slider position and direction
    slider_x = bar_x
    slider_direction = slider_speed

    # Initialize the clock
    clock = pg.time.Clock()

    def _score_hit() -> int:
        if target_x <= slider_x <= target_x + target_width:
            distance = abs(slider_x - (target_x + target_width / 2))
            val = round((distance / (target_width / 2)) * player.accuracy)
        elif sub1_x <= slider_x < target_x:
            distance = abs(sub1_x + sub1_width - slider_x)
            normalized_distance = distance / sub1_width
            val = round(player.accuracy + normalized_distance * player.acu)
        elif target_x + target_width < slider_x <= sub2_x + sub2_width:
            distance = slider_x - sub2_x
            normalized_distance = distance / sub2_width
            val = round(
                player.accuracy
                + (player.accuracy + player.acu - player.accuracy)
                * normalized_distance
            )
        else:
            if slider_x < sub1_x:
                distance = abs(slider_x - sub1_x)
                maxdist = max(1, sub1_x - bar_x)
            else:
                distance = abs(slider_x - (sub2_x + sub2_width))
                maxdist = max(1, bar_x + bar_length - (sub2_x + sub2_width))
            normalized_distance = min(distance / maxdist, 1)
            val = round(
                (player.accuracy + player.acu)
                + normalized_distance * (1000 - (player.accuracy + player.acu))
            )
        return max(0, min(1000, val))

    def _draw_timing(target_surf: pg.Surface, y_offset: int = 0) -> None:
        target_surf.fill(PURPLE)
        pg.draw.rect(target_surf, RED, (bar_x, bar_y + y_offset, bar_length, bar_height))
        pg.draw.rect(target_surf, RED_ORANGE, (sub1_x, sub1_y + y_offset, sub1_width, sub1_height))
        pg.draw.rect(target_surf, RED_ORANGE, (sub2_x, sub2_y + y_offset, sub2_width, sub2_height))
        pg.draw.rect(target_surf, YELLOW_ORANGE, ((target_x + sub1_x) // 2, sub1_y + y_offset, (target_width * 2 + sub1_width * 2) // 2, sub1_height))
        pg.draw.rect(target_surf, YELLOW, ((target_x + ((target_x + sub1_x) // 2)) // 2, sub1_y + y_offset, target_width + sub1_width // 2, sub1_height))
        pg.draw.rect(target_surf, GREEN, (target_x, target_y + y_offset, target_width, target_height))
        pg.draw.rect(target_surf, BLUE, (slider_x, bar_y + y_offset - (slider_height - bar_height) // 2, slider_width, slider_height))

    if gui:
        def _vp_draw(screen: pg.Surface, vp: pg.Rect) -> None:
            if prev_drawer is not None:
                prev_drawer(screen, vp)
            _draw_timing(panel, y_offset=46)
            lbl = ui.stage_font_title.render(
                f"ATTACK {monster.name}!  {chances - passes} chances left  [Enter / Click]",
                True, (246, 206, 90),
            )
            panel.blit(lbl, (panel.get_width() // 2 - lbl.get_width() // 2, 12))
            dst = ui.fit_rect(panel.get_width(), panel.get_height(), vp.inflate(-24, -24))
            scaled = pg.transform.smoothscale(panel, dst.size)
            screen.blit(scaled, dst)
            pg.draw.rect(screen, (120, 145, 195), dst, width=2, border_radius=6)

        ui.set_viewport_drawer(_vp_draw)

    # Main loop
    running = True
    try:
        while True:
            events = ui.poll_events() if gui else pg.event.get()
            for event in events:
                if event.type == pg.QUIT:
                    hit_v = 1000
                    running = False
                    break
                if event.type == pg.KEYDOWN and event.key in (
                    pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE
                ):
                    hit_v = _score_hit()
                    running = False
                    break
                if gui and event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                    if ui.viewport_rect.collidepoint(event.pos):
                        hit_v = _score_hit()
                        running = False
                        break

            if not running:
                if not gui:
                    wg and chwnd and wg.SetForegroundWindow(chwnd)
                    pg.quit()
                return hit_v

            slider_x += slider_direction
            if slider_x <= bar_x or slider_x + slider_width >= bar_x + bar_length:
                slider_direction = -slider_direction
                passes += 1
                if not gui:
                    pg.display.set_caption(f'ATTACK!!! {chances - passes} chances remaining!')

            if passes >= chances:
                hit_v = 1000
                running = False
                continue

            if gui:
                ui.present(force=True)
            else:
                _draw_timing(window, y_offset=0)
                pg.display.flip()

            clock.tick(fps)
    finally:
        if gui:
            ui.set_viewport_drawer(prev_drawer)
            ui.present(force=True)


def play_BGM():
    pg.mixer.music.load('game\_music\mus_date_fight.mp3')


def basic_player_prompt(*prompts):
    """Display response choices and return the 1-based selected index."""
    ui = get_ui()
    if ui and ui.is_ready():
        dprint('[r]', speed=0.0, end='')
        dprint('Select response: ')
        items = [(i + 1, f'<< "{p}" >>') for i, p in enumerate(prompts)]
        return ui.choose_option(items, allow_enter_default=True)

    input()

    while True:
        
        dprint('Select response: ')

        for i in range(len(prompts)):
            dprint(f'{i + 1}:  << "{prompts[i]}" >>', .008)

        user_in = input('Enter the number: ').strip()
        
        if user_in == '':
            user_in = '1'  # Default to the first option

        if user_in.isdigit():
            user_int = int(user_in)
            if 1 <= user_int <= len(prompts):
                return user_int


def ascci_fireworks():
    dprint('    COOOOONGRAAAAAAAAAAADUUULATIOOOOOOONNNSS!!!', .05)
    dprint(
        '''
                                                                        *,                  _`Y,           
           _Y                 `  \ | *                             *  `* .  ` *              >2``           
            7``                _`_^___`   BOOM!                  ` `* ,* .* `*  `*            2      CRACK! 
            2      CRACK!     *   /\ `        / |             * *`* *  * ** *, -` `,           2     ` v _  
             2     ` v _       `\  \   ` \ ` |`// /   ,      * *  * ,*   *`, ** ** *,*_ ` ~      2     7 `  
    _ ` ~      2     7 `  3~, \     \_` -\ \ |,/ /-  _   /   _ * *`, **` # * ``  **  * =*_ -      2   4   3 
     =*_ -      2   4   3       ----  \ - \ | | / =/ --/----  /  *  , ,`  .  x  *  .  / | \_    *  2 /   3  
    / | \_       2 /   3      --_--- \  ----\ /BANG!/ -------- *` `, *  * *   * ,*          \     \|    3   
          \      1    3       -----*---`-----X-------_--------  ,- * `,.*, * `. * .          \     1    3   
           \     1    3     = ---/-_--/ -/ / | \_\- \---_-----     ` /``  * `           SCREE!\    1    3   
      SCREE!\    1    3         ----  / -- -|||- --` \  ---- _     /        #  POW!           |     `\ 3    
            |     `\ 3       /      ``--/- /| |\ -\--``   \       /        /                   \   * |3     
             \      3      POP!    /   /   ||_  `  ' \           `        |             >\V/<   \  |/      
              \    /                      //     `                                        /`      \V
'''
    ,.0005)
    dprint('           YAAAAAAAAAAAAY!!!')


def damage_calculator(atk, level=1, power=0, f=0, d=0, num_targets=1, crit=False, special=False, condition=1, mon=0.0, other=1) -> int:
    critv = 1
    specv = 1
    if num_targets > 9:
        num_targets = 9
    if crit:
        critv = 1.5
    if special:
        specv = 1.15
    rand = random.randint(95,105) / 100
    base_damage = (2.1 + atk / 2.718) * (level ** .25) * ((1 + (f / 100)) / (1 + (d / 100)))
    final_damage = base_damage * (1.1 - num_targets / 10) * critv * specv * condition * (1 - (mon / 200)) * rand * other + power
    return round(final_damage)
