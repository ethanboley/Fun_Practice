
from actions import *
from monsters import init_enemies, Ally
from stages import BattleStage


class Battle:
    def __init__(self, player, xp_thresholds):
        self.active_player = player
        self.xp_thresholds = xp_thresholds
        self.type = 0
        self.active_monsters = []
        self.active_teamates = [self.active_player]
        self.full_parti = []
        self.name = 'battle'
        self.battle_options = ['attack', 'special', 'item', 'run', 'auto/controlled']
        self.all_monsters = init_enemies()
        self.last_outcome = 'victory'
        self.story_hook = None
        self._in_map_encounter = False

    def check_revived_allies(self):
        candidates = list(self.full_parti) + [a for a in self.active_player.allies if a not in self.full_parti]
        for ally in candidates:
            if isinstance(ally, Ally):
                if ally.hp > 0 and ally not in self.active_teamates:
                    self.active_teamates.append(ally)
                    if ally not in self.active_player.allies:
                        self.active_player.allies.append(ally)
                    if ally not in self.full_parti:
                        self.full_parti.append(ally)
                    dprint(f'{ally.name} rejoins the battle!')
        self.active_player.fix_team()

    def run(self, player=None, world=None, xp_thresholds=None):
        return self.regular([monster for monster in self.all_monsters if monster.name in player.monsters_seen])

    def regular(self, mon_list):
        # define the initial participants of this particular battle
        boss_dialog = None
        if not self.init_parti(mon_list, True, True, False, mon_list):
            return True
        # set seconds to 1
        seconds = 1
        # set round num to 1
        round_num = 0
        # set player mag val
        if self.active_player.mag != self.active_player.maxmag:
            self.active_player.mag += 1 + self.active_player.level
            if self.active_player.mag >= self.active_player.maxmag:
                self.active_player.mag = self.active_player.maxmag
        # describe the encounter
        dprint(f'You encounter a {self.active_monsters[-1].name}!')

        ui = get_ui()
        prev_drawer = ui.viewport_drawer if (ui and ui.is_ready()) else None
        if ui and ui.is_ready():
            stage = BattleStage(self, is_boss=False)
            ui.set_viewport_drawer(stage.draw)
            ui.present(force=True)

        try:
            # begin battle
            while self.active_player.is_alive() and len(self.active_monsters) != 0:
                # handle the rounds
                if seconds % 1000 == 1:
                    round_num += 1
                    dprint(f'Round {round_num}, FIGHT! ')
                # handle the player's turn
                ran = self.handle_fighter_turn(seconds, boss_dialog)
                if ran:
                    self.active_monsters.clear()
                    self.full_parti.clear()
                # go through the ally's turns
                self.handle_ally_turns(seconds, boss_dialog)
                # handle the monster's turns
                self.handle_monster_turns(seconds)
                if not self.active_player.is_alive():
                    self.active_teamates.clear()
                    self.full_parti.clear()
                    return False # tell the game the player is dead
                # add monsters to the battle if it lasts too long
                self.handle_additional_monsters(seconds, mon_list)
                # increment seconds
                seconds += 1
            
            self.active_teamates.clear()
            self.full_parti.clear()
            return True # tell the game the player is still alive
        finally:
            if ui and ui.is_ready():
                ui.set_viewport_drawer(prev_drawer)
                ui.present(force=True)

    def battle(self, mon_list: list, dialog=None, collective=False, surprise=False, boss_dialog=None):
        if self.story_hook and not self._in_map_encounter:
            handled, outcome = self.story_hook(
                mon_list=mon_list, dialog=dialog, collective=collective,
                surprise=surprise, boss_dialog=boss_dialog,
            )
            if handled:
                self.last_outcome = 'victory' if outcome else 'defeat'
                return bool(outcome)

        # Initialize monsters
        to_use_mons = mon_list.copy()  # Create a copy of the monster list
        is_boss = False
        for mon in mon_list:
            if hasattr(mon, 'phases'):
                is_boss = True

        self.init_parti(mon_list, False, collective, is_boss, to_use_mons)

        # Adjust player's magic stat
        if self.active_player.mag != self.active_player.maxmag:
            self.active_player.mag += 1 + self.active_player.level
            if self.active_player.mag > self.active_player.maxmag:
                self.active_player.mag = self.active_player.maxmag

        # Display dialog
        if dialog:
            dialog()

        # Display battle start message
        if is_boss:
            if len(self.active_monsters) > 1:
                for mon in self.active_monsters:
                    if hasattr(mon, 'title'):
                        dprint(f'The {mon.name} {mon.title} and its minions attack!')
            else:
                dprint(f'The {self.active_monsters[-1].name} {self.active_monsters[-1].title} attacks!')
        else:
            if collective:
                dprint('Enemies move in to attack!')
            else:
                dprint(f'A {self.active_monsters[-1].name} moves in to attack!')

        # Battle loop
        ui = get_ui()
        prev_drawer = ui.viewport_drawer if (ui and ui.is_ready()) else None
        if ui and ui.is_ready():
            stage = BattleStage(self, is_boss=is_boss)
            ui.set_viewport_drawer(stage.draw)
            ui.present(force=True)

        seconds = 1
        round_num = 0
        did_run = False
        try:
            while True:
                # Handle rounds
                if seconds % 1000 == 1:
                    round_num += 1
                    dprint(f'Round {round_num}, FIGHT!')

                # Handle surprise attacks (story battles only)
                if surprise and not is_boss:
                    dprint('Surprise round!')
                    ran = self.handle_fighter_turn(self.active_player.agi)
                    if ran:
                        did_run = True
                        to_use_mons.clear()
                        self.active_monsters.clear()
                        self.full_parti.clear()
                    surprise = False

                # Handle player's turn
                ran = self.handle_fighter_turn(seconds, boss_dialog=boss_dialog if is_boss else None)
                if ran and not is_boss:
                    did_run = True
                    to_use_mons.clear()
                    self.active_monsters.clear()
                    self.full_parti.clear()

                # Handle ally turns
                self.handle_ally_turns(seconds, boss_dialog)

                # Check win condition
                if len(to_use_mons) == 0 and len(self.active_monsters) == 0:
                    self.active_teamates.clear()
                    self.full_parti.clear()
                    self.last_outcome = 'ran' if did_run else 'victory'
                    return True

                # Add new monsters for story battles
                if not is_boss and len(self.active_monsters) == 0 and to_use_mons:
                    self.active_monsters.append(to_use_mons.pop())
                    if self.active_monsters[-1] not in self.full_parti:
                        self.full_parti.append(self.active_monsters[-1])
                    dprint(f'A {self.active_monsters[-1].name} closes in!')

                # Handle monster turns
                self.handle_monster_turns(seconds)
                if not self.active_player.is_alive():
                    self.active_teamates.clear()
                    self.full_parti.clear()
                    self.last_outcome = 'defeat'
                    return False

                # Handle boss turns (boss battles only)
                if is_boss:
                    self.handle_boss_turns(seconds)
                    if not self.active_player.is_alive():
                        self.active_teamates.clear()
                        self.full_parti.clear()
                        self.last_outcome = 'defeat'
                        return False

                seconds += 1
        finally:
            if ui and ui.is_ready():
                ui.set_viewport_drawer(prev_drawer)
                ui.present(force=True)

    def handle_fighter_turn(self, seconds, boss_dialog=['']):
        if seconds % self.active_player.agi == 0:
            # prompt for battle option
            ui = get_ui()
            if ui and ui.is_ready():
                items = [(i + 1, opt) for i, opt in enumerate(self.battle_options)]
                option = str(ui.choose_option(items, allow_enter_default=True))
            else:
                for i in range(len(self.battle_options)):
                    print(f'{i + 1}: {self.battle_options[i]}')
                option = dinput()

            if option in ['','1','0','f','F','fight','Fight','FIGHT','attack','a','A','Y','y','yes']:
                # define target
                if len(self.active_monsters) == 1:
                    target = self.active_monsters[-1]
                else:
                    dprint('target which monster')
                    target = get_list_option(self.active_monsters)
                
                # adjust player skill cooldown ??? 
                for skill in self.active_player.known_skills:
                    if skill.downtime < skill.cooldown:
                        skill.downtime += 1

                # attack
                self.active_player.attack(target, self.xp_thresholds)
                # update active monsters
                if not target.is_alive():
                    self.active_monsters.remove(target)
                if target.has_phases:
                    if target.hp <= 0:
                        if target.next_phase(self.active_player, boss_dialog, self.xp_thresholds):
                            self.active_monsters.remove(target)

            elif option in ['2','Skill','skill','s','S','spell','Spell','SKILL','SPELL']:
                # define the target
                if len(self.active_monsters) == 1:
                    target = self.active_monsters[-1]
                else:
                    dprint('target which monster')
                    target = get_list_option(self.active_monsters)
                # special attack
                self.active_player.special_attack(target, self.xp_thresholds)
                # update active monsters
                if not target.is_alive():
                    self.active_monsters.remove(target)
                if target.has_phases:
                    if target.hp <= 0:
                        if target.next_phase(self.active_player, boss_dialog, self.xp_thresholds):
                            self.active_monsters.remove(target)
                self.check_revived_allies()
            
            elif option in ['3', 'item', 'Item', 'i', 'I', 'bag', 'Bag', 'b', 'B']:
                # define the target
                dprint('Choose target:')
                target = get_list_option(self.full_parti)
                # use item
                self.active_player.use_item(target, self.xp_thresholds)
                # update active monsters
                if not target.is_alive():
                    if target in self.active_monsters:
                        self.active_monsters.remove(target)
                if hasattr(target, 'phases'):
                    if target.hp <= 0:
                        if target.next_phase(self.active_player, boss_dialog, self.xp_thresholds):
                            if target in self.active_monsters:
                                self.active_monsters.remove(target)
                self.check_revived_allies()
            
            elif option in ['4','run','Run','RUN','rUN','r','R','4: run','four','nigero','flee']:
                escape = sum(1 for _ in self.active_monsters if self.active_player.run())
                monster_count = len(self.active_monsters)
                match (monster_count, escape):
                    case (m, e) if e == m:
                        dprint(f'{self.active_player.name} escaped!')
                    case (m, e) if e == m - 1:
                        dprint(f'{self.active_player.name} made a narrow escape!')
                    case (m, e) if m >= 4 and e == m - 2:
                        dprint(f'{self.active_player.name} barely escaped with their life!')
                    case (m, e) if m >= 4 and e == m - 3:
                        dprint('Wow... miracles really do happen, don\'t they!')
                    case _:
                        dprint(f'{self.active_player.name} failed their escape attempt.')
                        return False
                if escape > 0:
                    self.active_monsters.clear()
                    self.active_teamates.clear()
                    self.full_parti.clear()
                return True

            else:
                self.active_player.auto_battle = not self.active_player.auto_battle

    def handle_ally_turns(self, seconds, boss_dialog):
        for ally in self.active_player.allies:
            if ally in self.active_teamates and seconds % ally.agi == 0 and len(self.active_monsters):
                target = ally.choose_target(self.active_monsters)
                ally.take_turn(target, self.active_player)
                if getattr(target, 'has_phases', False):
                    if target.hp <= 0:
                        if target.next_phase(self.active_player, boss_dialog, self.xp_thresholds):
                            self.active_monsters.remove(target)
                if not target.is_alive():
                    if target in self.active_monsters:
                        self.active_monsters.remove(target)
                    self.active_player.gain_xp(ceil(target.xp / (len(self.active_teamates))), self.xp_thresholds)
                self.check_revived_allies()

    def handle_monster_turns(self, seconds):
        for monster in self.active_monsters:
            if seconds % monster.agi == 0:
                target = monster.choose_target(self.active_teamates)
                if target is None:
                    break
                monster.attack(target)
                if not target.is_alive():
                    if target.hp < 0:
                        target.hp = 0
                    if target in self.active_teamates:
                        self.active_teamates.remove(target)
    
    def handle_boss_turns(self, seconds):
        for monster in self.active_monsters:
            if monster.has_phases:
                if seconds % monster.agi == 0:
                    target = monster.choose_target(self.active_teamates)
                    if target is None:
                        break
                    monster.fight(target)
                    if not target.is_alive():
                        if target.hp < 0:
                            target.hp = 0
                        if target in self.active_teamates:
                            self.active_teamates.remove(target)

    def handle_additional_monsters(self, seconds, mon_list):
        if seconds % 6000 == 0:
            self.active_monsters.append(choose_monster(self.active_player,mon_list))
            if self.active_monsters[-1] not in self.full_parti:
                self.full_parti.append(self.active_monsters[-1])
            dprint('The sound of battle and the smell of blood atracts')
            dprint(f'a {self.active_monsters[-1].name} which joins the fight!')

    def init_parti(self, mon_list, rand, collective, is_boss, to_use_mons):
        if not mon_list:
            dprint('You have no idea how to fight!')
            return False
        
        self.active_monsters.clear()
        self.active_teamates = [self.active_player]
        for ally in self.active_player.allies:
            if ally.is_alive() and ally not in self.active_teamates:
                self.active_teamates.append(ally)

        if rand:
            self.active_monsters.append(choose_monster(self.active_player, mon_list))
        else:
            if is_boss or collective:
                # Add all monsters at once for boss battles or collective story battles
                self.active_monsters.extend(to_use_mons)
                to_use_mons.clear()
            else:
                # Add one monster at a time for regular story battles
                self.active_monsters.append(to_use_mons.pop())

        for ally in self.active_teamates:
            if ally != self.active_player and ally not in self.active_player.allies:
                self.active_player.allies.append(ally)
        self.active_player.fix_team()

        self.full_parti = [self.active_player]
        for ally in self.active_player.allies:
            if ally not in self.full_parti:
                self.full_parti.append(ally)
        for mon in self.active_monsters:
            if mon not in self.full_parti:
                self.full_parti.append(mon)
        return True

