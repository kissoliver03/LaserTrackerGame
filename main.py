import os
import sys

if getattr(sys, "frozen", False):
    exe_dir = os.path.dirname(sys.executable)
    meipass_dir = getattr(sys, "_MEIPASS", exe_dir)
    if os.path.exists(os.path.join(exe_dir, "assets")):
        os.chdir(exe_dir)
    elif os.path.exists(os.path.join(meipass_dir, "assets")):
        os.chdir(meipass_dir)

from src.game.game import Game
import pygame

game = Game()

try:
    while game.running:
        game.curr_menu.display_menu()
        if game.running:
            game.game_loop()
finally:
    if hasattr(game, "vision_core") and game.vision_core:
        game.vision_core.stop()
    pygame.quit()