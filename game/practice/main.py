
from worlds import *
from actions import GameExit, initialize_pygame, shutdown_ui


def main_game():
    initialize_pygame()
    try:
        world_1 = WorldOne('Mainenkedren')
        world_1.introdction()
        complete = world_1.world_loop()
        if complete:
            world_2 = WorldTwo(
                'Mainenkedren',
                pc=world_1.pc,
                xp_thresholds=world_1.xp_thresholds,
            )
            complete = world_2.world_loop()
            if complete:
                pass  # complete = world_3.world_loop() # etc... vvv
    except GameExit:
        pass
    finally:
        shutdown_ui()


if __name__ == "__main__":
    main_game()
