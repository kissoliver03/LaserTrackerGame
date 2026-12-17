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