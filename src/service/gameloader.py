import os.path

from src.model.entity import Entity
import pygame


class GameLoader:
    def __init__(self, game, game_parser):
        self.game = game
        self.game_parser = game_parser


    def load(self):
        if self.game.is_game_selected:
            if self.game.selected_game:  #selected game path
                is_level_loaded = self.game_parser.parse_game(self.game.selected_game)

                if is_level_loaded:
                    try:
                        self.game.all_sprites = pygame.sprite.Group()
                        self.game.entities_by_name = {}
                        self.game.input_bindings = {}
                        self.game.sprite_groups = {}
                        self.game.players = {}
                        self.game.templates = {}
                        self.game.rule_timers = {}

                        layout_data = self.game_parser.get_layout()
                        map_size = layout_data.get('map_size', [32, 18])
                        if (
                            not isinstance(map_size, (list, tuple))
                            or len(map_size) != 2
                            or map_size[0] <= 0
                            or map_size[1] <= 0
                        ):
                            raise ValueError("Invalid map_size in layout")
                        self.game.map_size = map_size

                        bg_color = layout_data.get('background_color', [0, 0, 0])
                        if (
                            isinstance(bg_color, (list, tuple))
                            and len(bg_color) == 3
                            and all(isinstance(c, (int, float)) and 0 <= c <= 255 for c in bg_color)
                        ):
                            self.game.background_color = [int(c) for c in bg_color]
                        else:
                            self.game.background_color = [0, 0, 0]

                        bg_image_path = layout_data.get('background_image', None)
                        self.game.background_image = None

                        if bg_image_path:
                            abs_bg_path = os.path.abspath(bg_image_path)
                            if os.path.exists(abs_bg_path):
                                try:
                                    loaded_bg = pygame.image.load(abs_bg_path).convert_alpha()
                                    self.game.background_image = pygame.transform.scale(
                                        loaded_bg, (self.game.TARGET_W, self.game.TARGET_H)
                                    )
                                except Exception as e:
                                    print(f"GAMELOADER: Hiba a háttérkép betöltésekor: {e}")
                            else:
                                print(f"GAMELOADER: Nem található a háttérkép: {abs_bg_path}")

                        self.game.cell_w = self.game.TARGET_W / map_size[0]
                        self.game.cell_h = self.game.TARGET_H / map_size[1]

                        globals_data = self.game_parser.get_globals()
                        self.game.lives = globals_data.get('lives', None)
                        self.game.score = globals_data.get('score', None)

                        #Get entities from parsed .YAML
                        entities_data = self.game_parser.get_entities()
                        for entity in entities_data:
                            new_entity = Entity(self.game, entity, self.game.cell_w, self.game.cell_h)
                            self.game.all_sprites.add(new_entity)

                            self.game.entities_by_name[new_entity.name] = new_entity

                            group_name = new_entity.group
                            if group_name not in self.game.sprite_groups:
                                self.game.sprite_groups[group_name] = pygame.sprite.Group()
                            self.game.sprite_groups[group_name].add(new_entity)

                        #Get templates from parsed .YAML
                        templates_data = self.game_parser.get_templates()
                        if templates_data:
                            for template in templates_data:
                                self.game.templates[template.get('name')] = template

                        #Get inputs from parsed .YAML
                        input_data = self.game.game_parser.get_inputs()
                        active_sources = []
                        for input_item in input_data:
                            name = input_item.get('name')
                            source = input_item.get('source')
                            target = input_item.get('target')

                            if source:
                                active_sources.append(source)

                            if target in self.game.entities_by_name:
                                self.game.input_bindings[source] = self.game.entities_by_name[target]

                            self.game.players[name] = {
                                "lives": self.game.lives,
                                "score": 0
                            }

                        if hasattr(self.game, 'vision_core') and self.game.vision_core:
                            self.game.vision_core.set_active_sources(active_sources)

                        self.game.playing = True

                    except Exception as exc:
                        self.game.msg_popup("LOAD ERROR", [80, 140, 255], "Invalid YAML structure!")
                        self.game.playing = False
                        self.game.is_game_selected = False
                        self.game.curr_menu = self.game.game_selector
                        return

                else:
                    self.game.playing = False
                    self.game.is_game_selected = False
                    self.game.curr_menu.run_display = True
                    return

            else:
                self.game.playing = False
                self.game.is_game_selected = False
                self.game.curr_menu = self.game.game_selector
                return

    def validate_all_games(self):
        self.game.valid_games = []
        games_dir = os.path.abspath('assets/games')

        if not os.path.exists(games_dir):
            self.game.msg_popup("DIR ERROR", [80, 140, 255], "Games directory not found!")
            return

        game_files = [f for f in os.listdir(games_dir) if f.endswith(".yaml")]

        for file_name in game_files:
            file_path = os.path.join(games_dir, file_name)

            is_valid = self.game_parser.parse_game(file_path)

            if is_valid:
                try:
                    layout = self.game_parser.get_layout()
                    if not layout:
                        raise ValueError("Missing 'layout' section")

                    self.game.valid_games.append(file_name)
                except Exception as e:
                    self.game.msg_popup("STRUCT ERROR", [80, 140, 255], f"{file_name}: {str(e)}")