
from actions import dprint, dinput, define_xp_thresholds, bind_ui_context, get_ui
from stages import HubMap
from players import Fighter
# from monsters import init_enemies, drops
from misc import Hospital, Marketplace, Gym, Alchemy, Quit
from story.book_1 import *
from story.book_2 import *
import pickle
import glob
import datetime


skills = init_skills()
allies = init_allies()


def ensure_player_attributes(pc):
    if pc is None or not hasattr(pc, 'name'):
        return pc
    if 'world' not in pc.__dict__ or pc.world is None:
        if getattr(pc, 'progress', 0) >= 33 or str(getattr(pc, 'location', '')).startswith('2-'):
            pc.world = 2
        else:
            pc.world = 1
    if pc.world == 2 and getattr(pc, 'progress', 0) >= 33:
        pc.progress = 0
    defaults = {
        'mercy': 0,
        'monsters_seen': set(),
        'defense': 0,
        'points': 0,
        'total_points': 0,
        'hpp': 0,
        'atkp': 0,
        'acup': 0,
        'magp': 0,
        'agip': 0,
        'sklp': 0,
        'auto_battle': False,
        'visited_rooms': {},
        'map_state': None,
        'bonus_encounters': [],
    }
    for attr, val in defaults.items():
        if attr not in pc.__dict__:
            setattr(pc, attr, val)
    return pc


class SaveLoad:
    def __init__(self, xp_thresholds) -> None:
        self.name = 'Save/Load'
        self.xp_thresholds = xp_thresholds
    
    def run(self, player=None, world=None, xp_thresholds=None):
        if self.list_saves() and player != None:
            dprint('1: Save\n2: Load\n3: Erase save\n4: Return\n')
            user = dinput().strip().lower()
            if user in ['','s','save','1','o','one','w','d','x','z','a','q','1: save']:
                return self.save(player=player)
            elif user in ['l','load','2','t','two','r','f','g','y','6','5','2: load']:
                try:
                    return self.load()
                except EOFError as err:
                    dprint('The file was currupted!')
                    print(f'{err}\n\n')
                    dprint(' . . . ',.085)
                    dprint('Returning . . .')
                    return True
                except pickle.UnpicklingError as err:
                    dprint('The file was currupted!')
                    print(f'{err}\n\n')
                    dprint(' . . . ',.085)
                    dprint('Returning . . .')
                    return True
            elif user in ['e','3','erase','es','erase save','three','del','3: erase save']:
                self.delete_save()
                return True
            else:
                return True
        elif player != None:
            self.save(player=player)
            return True
        else:
            return True

    def list_saves(self):
        return sorted(glob.glob('*.pkl'), key=os.path.getmtime, reverse=True)
            
    def save(self, filename='', player:Fighter=None):
        dprint('Name your file (or hit enter for a default): ', end='')
        user = dinput().strip().lower()
        filename = user if user != '' else 'save_file'
        filename = filename + '.pkl'
        dprint(f'Your file is called: {filename}')
        with open(filename, 'wb') as file:
            pickle.dump(player, file)
        return True

    def load(self):
        # Newest saves first
        saves = self.list_saves()
        if not saves:
            dprint('No save files found.')
            return None

        dprint('Available save files:')
        for i, path in enumerate(saves, start=1):
            name = os.path.splitext(path)[0]
            dprint(f'{i}: {name}')

        while True:
            dprint('Enter a number or file name to load (or hit enter to cancel): ', end='')
            choice = dinput().strip().lower()

            if choice == '':
                return True
            if choice.isdigit() and 1 <= int(choice) <= len(saves):
                filename = saves[int(choice) - 1]
                break
            if choice + '.pkl' in saves:
                filename = choice + '.pkl'
                break
            dprint('That is not one of the listed save files. Try again.')

        try:
            with open(filename, 'rb') as file:
                return ensure_player_attributes(pickle.load(file))
        except (pickle.UnpicklingError, EOFError, AttributeError):
            dprint('The file was currupted!')
            return True
        except FileNotFoundError:
            dprint(f'No save file found at {filename}.')
            return True

    def delete_save(self):
        saves = self.list_saves()
        if not saves:
            dprint('No save files found.')
            return
        for i, path in enumerate(saves, start=1):
            dprint(f'  {i}. {os.path.splitext(path)[0]}')
        dprint('Enter a number to delete (or hit enter to cancel): ', end='')
        choice = dinput().strip()
        if choice.isdigit() and 1 <= int(choice) <= len(saves):
            os.remove(saves[int(choice) - 1])
            dprint('Save deleted.')

    def choose_save(self):
        """Show available saves and return the chosen filename, or None."""
        saves = self.list_saves()
        if not saves:
            return None

        dprint('Available save files:')
        for i, path in enumerate(saves, start=1):
            name = os.path.splitext(path)[0]
            dprint(f'{i}: {name}')

        while True:
            dprint('Enter a number or file name to load (or hit enter to cancel): ', end='')
            choice = dinput().strip().lower()

            if choice == '':
                return None
            if choice.isdigit() and 1 <= int(choice) <= len(saves):
                return saves[int(choice) - 1]
            if choice + '.pkl' in saves:
                return choice + '.pkl'
            dprint('That is not one of the listed save files. Try again.')

# -------------------------------------
# ------------ WORLD 1 ----------------
# -------------------------------------

class WorldOne:
    def __init__(self, name):
        self.name = name
        self.number = 1
        self.mon_list = init_enemies()
        self.world_monsters = [monster for monster in self.mon_list if 1 in monster.world]
        self.xp_thresholds:dict = define_xp_thresholds()
        self.save_system = SaveLoad(self.xp_thresholds)
        bind_ui_context(world=self, xp_thresholds=self.xp_thresholds)
        self.pc = self.create_character()
        bind_ui_context(player=self.pc, world=self, xp_thresholds=self.xp_thresholds)
        self.book_one = BookOne(self.pc, self.xp_thresholds)
        self.book_two = BookTwo(self.pc, self.xp_thresholds)
        self.hub_map = HubMap()
        self.world_options = self.update_world_options()

    def create_character(self):
        if self.save_system.list_saves():
            dprint('You have a save file available. \nLoad? \n1: Y \n2: N')
            uload = dinput().strip().lower()
            if uload in ['0','1','','!',')','q','`','y','t','g','h','u','6','7','yes','l','load','?','1: y','1: yes','1:y','sure','s','i would like to load the file thank you','one','uno','e','w','3','load? 1: y']:
                pc = self.load()
                if pc != None:
                    return ensure_player_attributes(pc)
        dprint('What is your name: ')
        pname = dinput()
        dprint(f'Is {pname} male or female?')
        ugender = dinput().strip().lower()
        if ugender in ['2','f','3','female','fe','iron','not male','girl','g','ggs',f'{pname} is a female.','d','r','c','v','t','i','q','w','e','6','x','xx','fem','two','too','lady','l','wow, a lady knight!','h']:
            pgender = 'Female'
        else:
            pgender = 'Male'
        if pname == '' and pgender == 'Female':
            pname = 'Reyna'
        elif pname == '' and pgender == 'Male':
            pname = 'Rowan'
        if pname == 'admin':
            print(f'hello {pname}, enter the book number you would like to skip to:')
            try:
                book = int(dinput().lower().strip())
            except ValueError:
                book = 1
            print(f'What would you actually like your name to be:')
            pname = dinput().strip()
            if book == 1:
                pc = Fighter(pname, pgender, 10, 2, 0, 1, 690, 3)
            elif book == 2:
                print('In preparation, you need to be leveled properly as follows:')
                pc = Fighter(pname, pgender, 10, 2, 0, 1, 710, 100, progress=0, world=2)
                pc.gain_xp_quietly(3000, self.xp_thresholds)
            elif book == 3:
                print('In preparation, you need to be leveled properly as follows:')
                pc = Fighter(pname, pgender, 10, 2, 0, 1, 720, 100, progress=0, world=3)
                pc.gain_xp_quietly(15000, self.xp_thresholds)
            else:
                pc = Fighter(pname, pgender, 10000, 5000, 0, 1, 999, 100000)
            return ensure_player_attributes(pc)
        if pname == 'debug':
            pc = Fighter(pname, pgender, 23, 4, 300, 3, 755, 30, 7)
            return ensure_player_attributes(pc)
        else:
            pc = Fighter(pname, pgender, 10, 2, 0, 1, 690, 3)
            return ensure_player_attributes(pc)

    def load(self):
        filename = self.save_system.choose_save()
        if filename is None:
            print('No save file selected.')
            return None

        try:
            with open(filename, 'rb') as save_file:
                pc = pickle.load(save_file)
        except (EOFError, pickle.UnpicklingError, AttributeError) as err:
            dprint('The file was corrupted!')
            print(f'{err}\n\n')
            dprint(' . . . ', .085)
            dprint('Creating new character . . .')
            return None
        except FileNotFoundError:
            print(f'No save file found at {filename}.')
            return None

        print(f'Game loaded from {filename}.')
        return ensure_player_attributes(pc)

    def introdction(self):
        if self.pc.xp <= 0:
            ui = get_ui()
            pause = ui.wait if (ui and ui.is_ready()) else time.sleep
            pause(1)
            dprint('.   .   .')
            pause(1)
            sys.stdout.flush()
            pause(1)
            dprint(f'. . . {self.pc.name[-3:]} . . .')
            pause(1)
            dprint(f'. . . {self.pc.name}!')
            pause(.30)
            dprint(f'Come one wake up, {self.pc.name}!')
            dprint('You just collapsed all the sudden are you ok?')
            dprint('Look, were still on our way back to town. Its not safe here!')
            dprint('Lets get going...')
            self.pc.xp += 1

    def update_world_options(self):
        battle = Battle(self.pc,self.xp_thresholds)
        hospital = Hospital('greentown hospital', self.pc.level)
        market = Marketplace('greentown market', self.pc.level, self.xp_thresholds, self)
        gym = Gym(self.pc)
        save_load = SaveLoad(self.xp_thresholds)
        quit_game = Quit()
        alchemy = Alchemy()
        world_options = []

        if self.pc.progress == 0:
            world_options.append(self.book_one)
        if self.pc.progress > 0:
            world_options.append(self.book_one)
            world_options.append(battle)
            if self.pc.location in ['1-1','1-3']:
                world_options.append(hospital)
                world_options.append(market)
            if self.pc.level > 2:
                world_options.append(gym)
                if self.pc.level > 2 and (self.pc.location in ['1-1','1-3']):
                    world_options.append(hospital) if hospital not in world_options else None
                    world_options.append(market) if hospital not in world_options else None
                    pass
                world_options.append(alchemy)
        world_options.append(save_load)
        world_options.append(quit_game)
        return world_options

    def world_loop(self):
        while True:
            bind_ui_context(player=self.pc, world=self, xp_thresholds=self.xp_thresholds)
            if getattr(self.pc, 'world', 1) >= 2 or self.pc.progress >= 33:
                return True

            self.world_options = self.update_world_options()

            ui = get_ui()
            if ui and ui.is_ready():
                action = self.hub_map.pick_action(self.world_options, self)
            else:
                print()
                dprint(f'<<------->> {self.name} <<------->>',.085)
                dinput(f'{self.pc.progress}/32 - {self.number}\n')
                time.sleep(1)
                action = get_list_option(self.world_options)

            playing = action.run(self.pc, self, self.xp_thresholds)

            if hasattr(playing, 'title'):
                self.pc = playing
                playing = self.pc.is_alive()
            if playing is None:
                playing = True
            if not playing:
                return False
            if self.pc.progress >= 33 or getattr(self.pc, 'world', 1) >= 2:
                return True
            self.pc.fix_team()
    
    def reset_monsters(self):
        self.mon_list = init_enemies()
        self.world_monsters = [mon for mon in self.mon_list if 1 in mon.world]


# -------------------------------------
# ------------ WORLD 2 ----------------
# -------------------------------------

class WorldTwo(WorldOne):
    def __init__(self, name, pc=None, xp_thresholds=None):
        self.name = name
        self.number = 2
        self.mon_list = init_enemies()
        self.world_monsters = [monster for monster in self.mon_list if 2 in monster.world]
        self.xp_thresholds = xp_thresholds if xp_thresholds is not None else define_xp_thresholds()
        self.save_system = SaveLoad(self.xp_thresholds)
        self.pc = pc if pc is not None else self.create_character()
        self.pc.world = 2
        if getattr(self.pc, 'progress', 0) >= 33:
            self.pc.progress = 0
        bind_ui_context(player=self.pc, world=self, xp_thresholds=self.xp_thresholds)
        self.book_two = BookTwo(self.pc, self.xp_thresholds)
        self.hub_map = HubMap()
        self.world_options = self.update_world_options()

    def update_world_options(self):
        battle = Battle(self.pc, self.xp_thresholds)
        gym = Gym(self.pc)
        save_load = SaveLoad(self.xp_thresholds)
        quit_game = Quit()
        alchemy = Alchemy()
        world_options = []

        world_options.append(self.book_two)
        if self.pc.progress > 0:
            world_options.append(battle)
            if self.pc.level > 2:
                world_options.append(gym)
                world_options.append(alchemy)
        world_options.append(save_load)
        world_options.append(quit_game)
        return world_options

    def world_loop(self):
        while True:
            bind_ui_context(player=self.pc, world=self, xp_thresholds=self.xp_thresholds)
            if getattr(self.pc, 'world', 2) > 2 or self.pc.progress >= 33:
                return True

            self.world_options = self.update_world_options()

            ui = get_ui()
            if ui and ui.is_ready():
                action = self.hub_map.pick_action(self.world_options, self)
            else:
                print()
                dprint(f'<<------- {self.name} ------->>', .085)
                dinput(f'{self.pc.progress}/32 - {self.number}\n')
                action = get_list_option(self.world_options)

            playing = action.run(self.pc, self, self.xp_thresholds)

            if hasattr(playing, 'title'):
                self.pc = playing
                playing = self.pc.is_alive()
            if playing is None:
                playing = True
            if not playing:
                return False
            if self.pc.progress >= 33 or getattr(self.pc, 'world', 2) > 2:
                return True
            self.pc.fix_team()

    def reset_monsters(self):
        self.mon_list = init_enemies()
        self.world_monsters = [mon for mon in self.mon_list if 2 in mon.world]
