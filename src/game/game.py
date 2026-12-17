import ctypes
import random
import operator
import sys
import time
import pygame
import copy

from src.game.menu import *
from src.core.laserbuffer import LaserBuffer
from src.core.vision import VisionCore
from src.service.gameloader import GameLoader
from src.service.gameparser import GameParser
from src.model.entity import Entity

class Game:
    def __init__(self):
        if sys.platform == "win32":
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                try:
                    ctypes.windll.user32.SetProcessDPIAware()
                except Exception:
                    pass

        pygame.init()

        self.clock = pygame.time.Clock()

        self.running, self.playing = True, False
        self.UP_KEY, self.DOWN_KEY, self.START_KEY, self.BACK_KEY, self.ESC_KEY, self.LEFT_KEY, self.RIGHT_KEY = False, False, False, False, False, False, False

        screen_info = pygame.display.Info()
        self.DISPLAY_W, self.DISPLAY_H = screen_info.current_w, screen_info.current_h
        self.TARGET_W, self.TARGET_H = 1920, 1080

        self.scale = min(self.DISPLAY_W / self.TARGET_W, self.DISPLAY_H / self.TARGET_H)
        self.scaled_w = int(round(self.TARGET_W * self.scale))
        self.scaled_h = int(round(self.TARGET_H * self.scale))
        self.offset_x = (self.DISPLAY_W - self.scaled_w) // 2
        self.offset_y = (self.DISPLAY_H - self.scaled_h) // 2

        self.window = pygame.display.set_mode((self.DISPLAY_W, self.DISPLAY_H), pygame.FULLSCREEN)
        self.display = pygame.Surface((self.TARGET_W, self.TARGET_H)).convert()
        self.needs_scaling = (self.DISPLAY_W != self.TARGET_W or self.DISPLAY_H != self.TARGET_H)
        self.scaled_surface = (
            pygame.Surface((self.scaled_w, self.scaled_h)).convert()
            if self.needs_scaling
            else None
        )

        self.font_name = os.path.abspath("assets/font/ByteBounce.ttf")
        self.font_cache = {}

        self.BLACK, self.WHITE = (0, 0, 0), (255, 255, 255)
        self.background_color = self.BLACK

        self.laser_buffer = LaserBuffer()
        self.pointer_state = None

        self.selected_camera_id = 0

        self.active_sources = None
        self.vision_core = VisionCore(self.active_sources, self.TARGET_W, self.TARGET_H)
        self.vision_core.start(self.selected_camera_id)

        self.main_menu = MainMenu(self)
        self.game_selector = GameSelector(self)
        self.options = Options(self)
        self.screen_calibrations = ScreenCalibration(self, self.vision_core)
        self.curr_menu = self.main_menu

        self.game_parser = GameParser(self)

        self.game_loader = GameLoader(self, self.game_parser)

        self.selected_game = None
        self.is_game_selected = False


        self.all_sprites = None

        self.cell_h = None
        self.cell_w = None
        self.map_size = None

        self.entities_by_name = {}
        self.input_bindings = {}
        self.templates = {}
        self.rule_timers = {}

        self.operators = {
            "<": operator.lt,
            ">": operator.gt,
            "<=": operator.le,
            ">=": operator.ge,
            "==": operator.eq,
            "!=": operator.ne
        }

        self.sprite_groups = {}

        self.players = {}
        self.score = None

        self.mouse_enabled = False
        self.mouse_last_x = 0
        self.mouse_last_y = 0

        self.main_menu_music = None
        try:
            self.main_menu_music = pygame.mixer.Sound("assets/sound/mainmenu.mp3")
            self.main_menu_music.play(loops=-1)
        except (pygame.error, FileNotFoundError, OSError) as exc:
            print(f"AUDIO: Nem sikerült betölteni a menüzenét: {exc}")
        self.sound_effects = {}
        self.music_enabled = self.main_menu_music is not None

        self.background_image = None

        self.hud_hover_start_time = 0
        self.hud_back_rect = None
        self.hud_target_lost_time = 0

        self.game_loader.validate_all_games()



    def game_loop(self):
        self.game_loader.load()

        for source_name, target_entity in self.input_bindings.items():
            if target_entity:
                self.vision_core.last_positions[source_name] = (target_entity.rect.centerx, target_entity.rect.centery)

                self.mouse_last_x = target_entity.rect.centerx
                self.mouse_last_y = target_entity.rect.centery

                if source_name == "laser_red":
                    self.mouse_last_x = target_entity.rect.centerx
                    self.mouse_last_y = target_entity.rect.centery

            buffer = self.vision_core.get_buffer(source_name)
            if buffer:
                buffer.clear()


        countdown_start = time.time()
        countdown_duration = 5

        while self.playing:
            elapsed = time.time() - countdown_start
            remaining = int(countdown_duration - elapsed) + 1

            if remaining <= 0:
                break

            self.check_events()
            if self.ESC_KEY:
                self.playing = False
                self.is_game_selected = False
                self.curr_menu = self.game_selector
                break

            if self.background_image:
                self.display.blit(self.background_image, (0, 0))
            else:
                self.display.fill(self.background_color)

            self.all_sprites.draw(self.display)

            if self.mouse_enabled:
                laser_visible = pygame.mouse.get_pressed()[0]
                if laser_visible:
                    mx, my = self.get_mouse_pos()
                    self.mouse_last_x = max(0, min(self.TARGET_W, mx))
                    self.mouse_last_y = max(0, min(self.TARGET_H, my))

                x = self.mouse_last_x
                y = self.mouse_last_y

                target_entity = self.input_bindings.get("laser_red")
                if target_entity:
                    if "y" in target_entity.constraints:
                        target_entity.rect.centery = y
                    elif "x" in target_entity.constraints:
                        target_entity.rect.centerx = x
                    else:
                        target_entity.rect.center = (x, y)
            else:
                for source_name, target_entity in self.input_bindings.items():
                    buffer = self.vision_core.get_buffer(source_name)
                    if buffer:
                        pointer_state = buffer.get_latest()
                        if pointer_state and pointer_state.laser_visible:
                            x = pointer_state.x
                            y = pointer_state.y

                            if "x" in target_entity.constraints:
                                target_entity.rect.centerx = x
                            elif "y" in target_entity.constraints:
                                target_entity.rect.centery = y
                            else:
                                target_entity.rect.center = (x, y)

            self.draw_text(str(remaining), 200, self.TARGET_W / 2, self.TARGET_H / 2,
                           (80, 150, 255))

            self.present()

            self.clock.tick(60)
            self.reset_keys()

        while self.playing:
            self.check_events()

            if self.ESC_KEY:
                self.playing = False
                self.is_game_selected = False
                self.curr_menu = self.game_selector
                break

            for player_name, stats in self.players.items():
                if stats["lives"] is not None and stats["lives"] <= 0:
                    self.msg_popup("GAME OVER", [80, 140, 255], f"{player_name} LOST")
                    self.playing = False
                    self.is_game_selected = False
                    self.curr_menu = self.game_selector
                    break

                elif self.score is not None and stats["score"] >= self.score:
                    self.msg_popup("YOU WIN", [80, 150, 255], f"{player_name} WON")
                    self.playing = False
                    self.is_game_selected = False
                    self.curr_menu = self.game_selector
                    break

            if not self.playing:
                break

            if self.background_image:
                self.display.blit(self.background_image, (0, 0))
            else:
                self.display.fill(self.background_color)

            self.all_sprites.update()
            self.rule_processor()
            self.all_sprites.draw(self.display)

            if self.mouse_enabled:
                laser_visible = pygame.mouse.get_pressed()[0]

                if laser_visible:
                    mx, my = self.get_mouse_pos()
                    self.mouse_last_x = max(0, min(self.TARGET_W, mx))
                    self.mouse_last_y = max(0, min(self.TARGET_H, my))

                x = self.mouse_last_x
                y = self.mouse_last_y

                target_entity = self.input_bindings.get("laser_red")
                if target_entity:
                    if "y" in target_entity.constraints:
                        target_entity.rect.centery = y
                    elif "x" in target_entity.constraints:
                        target_entity.rect.centerx = x
                    else:
                        target_entity.rect.center = (x, y)


            else:
                for source_name, target_entity in self.input_bindings.items():
                    buffer = self.vision_core.get_buffer(source_name)

                    if buffer:
                        pointer_state = buffer.get_latest()

                        if pointer_state and pointer_state.laser_visible:
                            x = pointer_state.x
                            y = pointer_state.y

                            if "x" in target_entity.constraints:
                                target_entity.rect.centerx = x
                            elif "y" in target_entity.constraints:
                                target_entity.rect.centery = y
                            else:
                                target_entity.rect.center = (x, y)

            self.draw_hud()

            laser_positions = []
            if self.mouse_enabled:
                if pygame.mouse.get_pressed()[0]:
                    laser_positions.append(self.get_mouse_pos())
            else:
                for laser_name in ["laser_red", "laser_green"]:
                    buffer = self.vision_core.get_buffer(laser_name)
                    if buffer:
                        pointer_state = buffer.get_latest()
                        if pointer_state and pointer_state.laser_visible:
                            laser_positions.append((pointer_state.x, pointer_state.y))

            on_target = bool(self.hud_back_rect) and any(
                self.hud_back_rect.collidepoint(px, py) for px, py in laser_positions
            )

            if not on_target:
                if self.hud_hover_start_time > 0:
                    if self.hud_target_lost_time == 0:
                        self.hud_target_lost_time = time.time()
                    elif time.time() - self.hud_target_lost_time > 0.3:
                        self.hud_hover_start_time = 0
                        self.hud_target_lost_time = 0
            else:
                self.hud_target_lost_time = 0

                if self.hud_hover_start_time == 0:
                    self.hud_hover_start_time = time.time()
                else:
                    elapsed = time.time() - self.hud_hover_start_time
                    progress = min(1.0, elapsed / 2.0)

                    fill_width = int(self.hud_back_rect.width * progress)
                    if fill_width > 0:
                        bar_height = 10
                        fill_rect = pygame.Rect(self.hud_back_rect.x, self.hud_back_rect.bottom - bar_height,
                                                fill_width, bar_height)
                        pygame.draw.rect(self.display, (80, 150, 255), fill_rect)

                    pygame.draw.rect(self.display, (255, 255, 255), self.hud_back_rect, 2)

                    if elapsed >= 2.0:
                        self.playing = False
                        self.is_game_selected = False
                        self.curr_menu = self.game_selector
                        self.hud_hover_start_time = 0

            self.present()

            self.clock.tick(60)

            self.reset_keys()

        if hasattr(self, 'vision_core') and self.vision_core:
            self.vision_core.set_active_sources([])


    def check_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running, self.playing = False, False
                self.curr_menu.run_display = False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN:
                    self.START_KEY = True
                if event.key == pygame.K_BACKSPACE:
                    self.BACK_KEY = True
                if event.key == pygame.K_DOWN:
                    self.DOWN_KEY = True
                if event.key == pygame.K_UP:
                    self.UP_KEY = True
                if event.key == pygame.K_ESCAPE:
                    self.ESC_KEY = True
                if event.key == pygame.K_LEFT:
                    self.LEFT_KEY = True
                if event.key == pygame.K_RIGHT:
                    self.RIGHT_KEY = True

    def reset_keys(self):
        self.UP_KEY, self.DOWN_KEY, self.START_KEY, self.BACK_KEY, self.ESC_KEY, self.LEFT_KEY, self.RIGHT_KEY = False, False, False, False, False, False, False

    def present(self):
        if self.needs_scaling:
            self.window.fill(self.BLACK)
            try:
                pygame.transform.smoothscale(
                    self.display, (self.scaled_w, self.scaled_h), self.scaled_surface
                )
            except ValueError:
                pygame.transform.scale(
                    self.display, (self.scaled_w, self.scaled_h), self.scaled_surface
                )
            self.window.blit(self.scaled_surface, (self.offset_x, self.offset_y))
        else:
            self.window.blit(self.display, (0, 0))
        pygame.display.update()

    def get_mouse_pos(self):
        mx, my = pygame.mouse.get_pos()
        tx = (mx - self.offset_x) / self.scale
        ty = (my - self.offset_y) / self.scale
        return (int(tx), int(ty))

    def get_font(self, size):
        size = max(1, int(size))
        font = self.font_cache.get(size)
        if font is None:
            font = pygame.font.Font(self.font_name, size)
            self.font_cache[size] = font
        return font

    def draw_text(self, text, size, x, y, color):
        font = self.get_font(size)
        text_surface = font.render(text, True, color)
        text_rect = text_surface.get_rect()
        text_rect.center = (x, y)
        self.display.blit(text_surface, text_rect)

    def draw_hud(self):
        font = self.get_font(50)
        large_font = self.get_font(90)

        back_text = "X"
        back_surface = large_font.render(back_text, True, (self.WHITE))
        self.hud_back_rect = back_surface.get_rect(topleft=(20, 10))
        self.display.blit(back_surface, self.hud_back_rect)

        start_y = 20
        vertical_spacing = 60

        for index, (player_name, stats) in enumerate(self.players.items()):
            current_lives = stats.get("lives", None)
            current_score = stats.get("score", 0)

            display_name = f"{player_name.upper()}   " if len(self.players) > 1 else ""
            lives_part = f"LIVES: {current_lives}   " if current_lives is not None else ""

            hud_text = f"{display_name}{lives_part}SCORE: {current_score}"

            text_surface = font.render(hud_text, True, self.WHITE)

            current_y = start_y + (index * vertical_spacing)
            text_rect = text_surface.get_rect(topright=(self.TARGET_W - 20, current_y))

            self.display.blit(text_surface, text_rect)

    def msg_popup(self, title, title_color, text):
        popup_running = True
        self.reset_keys()

        popup_hover_time = 0
        popup_lost_time = 0

        prev_sources = None
        if hasattr(self, 'vision_core') and self.vision_core:
            prev_sources = list(self.vision_core.active_sources)
            self.vision_core.set_active_sources(["laser_red", "laser_green"])

        try:
            while popup_running and self.running:
                self.check_events()

                box_w = max(500, min(self.TARGET_W - 100, len(text) * 32 + 120))
                box_h = 300
                box_x = (self.TARGET_W - box_w) / 2
                box_y = (self.TARGET_H - box_h) / 2

                if self.START_KEY or self.ESC_KEY or not self.running:
                    popup_running = False
                    self.reset_keys()
                    break

                self.display.fill(self.BLACK)

                pygame.draw.rect(self.display, (30, 30, 30), (box_x, box_y, box_w, box_h))
                pygame.draw.rect(self.display, self.WHITE, (box_x, box_y, box_w, box_h), 4)

                self.draw_text(title, 80, self.TARGET_W / 2, box_y + 50, title_color)
                self.draw_text(text, 40, self.TARGET_W / 2, self.TARGET_H / 2, self.WHITE)

                ok_y = box_y + box_h - 50
                self.draw_text("OK", 60, self.TARGET_W / 2, ok_y, self.WHITE)

                font = self.get_font(60)
                ok_surface = font.render("OK", True, self.WHITE)

                base_rect = ok_surface.get_rect(center=(self.TARGET_W / 2, ok_y))
                ok_rect = base_rect.inflate(80, 30)

                laser_positions = []
                if self.mouse_enabled:
                    if pygame.mouse.get_pressed()[0]:
                        laser_positions.append(self.get_mouse_pos())
                elif hasattr(self, 'vision_core') and self.vision_core:
                    for laser_name in ["laser_red", "laser_green"]:
                        buffer = self.vision_core.get_buffer(laser_name)
                        if buffer:
                            pointer_state = buffer.get_latest()
                            if pointer_state and pointer_state.laser_visible:
                                laser_positions.append((pointer_state.x, pointer_state.y))

                on_target = any(ok_rect.collidepoint(px, py) for px, py in laser_positions)

                if not on_target:
                    if popup_hover_time > 0:
                        if popup_lost_time == 0:
                            popup_lost_time = time.time()
                        elif time.time() - popup_lost_time > 0.3:
                            popup_hover_time = 0
                            popup_lost_time = 0
                else:
                    popup_lost_time = 0
                    if popup_hover_time == 0:
                        popup_hover_time = time.time()
                    else:
                        elapsed = time.time() - popup_hover_time
                        progress = min(1.0, elapsed / 2.0)

                        fill_width = int(ok_rect.width * progress)
                        if fill_width > 0:
                            bar_height = 10
                            fill_rect = pygame.Rect(ok_rect.x, ok_rect.bottom - bar_height, fill_width, bar_height)
                            pygame.draw.rect(self.display, (80, 150, 255), fill_rect)

                        pygame.draw.rect(self.display, (255, 255, 255), ok_rect, 2)

                        if elapsed >= 2.0:
                            popup_running = False
                            popup_hover_time = 0
                            popup_lost_time = 0

                self.present()
                self.clock.tick(60)
                self.reset_keys()
        finally:
            if prev_sources is not None and hasattr(self, 'vision_core') and self.vision_core:
                self.vision_core.set_active_sources(prev_sources)


    def rule_processor(self):
        try:
            rules_data = self.game_parser.get_rules()

            for rule in rules_data:
                condition = rule.get("condition", {})
                actions = rule.get("action", [])

                condition_type = condition.get("type", {})
                condition_target = condition.get("targets", [])

                rule_triggered = False
                triggered_entities = []
                collision_pairs = {}

                if condition_type == "collision":
                    target_1 = condition_target[0] if len(condition_target) > 0 else None
                    target_2 = condition_target[1] if len(condition_target) > 1 else None

                    group_1 = self.sprite_groups.get(target_1) if target_1 else None
                    group_2 = self.sprite_groups.get(target_2) if target_2 else None

                    if group_1 and group_2:
                        collisions = pygame.sprite.groupcollide(group_1, group_2, False, False)

                        if collisions:
                            rule_triggered = True
                            triggered_entities.extend(collisions.keys())
                            collision_pairs = collisions

                elif condition_type == "position" and len(condition_target) == 1:
                    target_group = self.sprite_groups.get(condition_target[0])

                    if target_group:
                        condition_axis = condition.get("axis", {})
                        condition_operator = condition.get("operator", {})
                        condition_value = condition.get("value", 0)

                        operator_function = self.operators.get(condition_operator)

                        if operator_function and condition_axis in ["x", "y"]:

                            for sprite in target_group:

                                if condition_axis == "x":
                                    limit = self.cell_w * condition_value
                                    current_pos = sprite.rect.centerx
                                else:
                                    limit = self.cell_h * condition_value
                                    current_pos = sprite.rect.centery

                                if operator_function(current_pos, limit):
                                    rule_triggered = True
                                    triggered_entities.append(sprite)

                elif condition_type == "timer":
                    interval = condition.get("interval", 1000) / 1000.0
                    repeat = condition.get("repeat", False)
                    current_time = time.time()

                    if "last_time" not in condition:
                        condition["last_time"] = current_time

                    last_time = condition["last_time"]

                    if last_time is not None:
                        if current_time - last_time >= interval:
                            rule_triggered = True

                            if repeat:
                                condition["last_time"] = current_time
                            else:
                                condition["last_time"] = None

                elif condition_type == "count":
                    if not condition_target:
                        continue
                    target_group = self.sprite_groups.get(condition_target[0])

                    current_count = len(target_group) if target_group else 0

                    condition_operator = condition.get("operator", "==")
                    condition_value = condition.get("value", 0)

                    operator_function = self.operators.get(condition_operator)

                    if operator_function and operator_function(current_count, condition_value):
                        rule_triggered = True



                if rule_triggered:
                    for action in actions:
                        action_type = action.get("type", {})

                        if action_type == "bounce":
                            axis = action.get("axis", "x")
                            mode = action.get("mode", "normal")

                            max_deviation = 15

                            for entity in triggered_entities:
                                hit_sprite = None

                                if entity in collision_pairs and len(collision_pairs[entity]) > 0:
                                    hit_sprite = collision_pairs[entity][0]

                                if axis == "x":
                                    if hit_sprite:
                                        if entity.vel_x > 0 and entity.rect.centerx < hit_sprite.rect.centerx:
                                            entity.rect.right = hit_sprite.rect.left
                                            entity.vel_x *= -1

                                            if mode == "paddle":
                                                offset = entity.rect.centery - hit_sprite.rect.centery
                                                normalized = offset / max(1, hit_sprite.rect.height / 2)
                                                entity.vel_y = normalized * max_deviation

                                        elif entity.vel_x < 0 and entity.rect.centerx > hit_sprite.rect.centerx:
                                            entity.rect.left = hit_sprite.rect.right
                                            entity.vel_x *= -1

                                            if mode == "paddle":
                                                offset = entity.rect.centery - hit_sprite.rect.centery
                                                normalized = offset / max(1, hit_sprite.rect.height / 2)
                                                entity.vel_y = normalized * max_deviation
                                    else:
                                        entity.vel_x *= -1

                                elif axis == "y":
                                    if hit_sprite:
                                        if entity.vel_y > 0 and entity.rect.centery < hit_sprite.rect.centery:
                                            entity.rect.bottom = hit_sprite.rect.top
                                            entity.vel_y *= -1

                                            if mode == "paddle":
                                                offset = entity.rect.centerx - hit_sprite.rect.centerx
                                                normalized = offset / max(1, hit_sprite.rect.width / 2)
                                                entity.vel_x = normalized * max_deviation

                                        elif entity.vel_y < 0 and entity.rect.centery > hit_sprite.rect.centery:
                                            entity.rect.top = hit_sprite.rect.bottom
                                            entity.vel_y *= -1

                                            if mode == "paddle":
                                                offset = entity.rect.centerx - hit_sprite.rect.centerx
                                                normalized = offset / max(1, hit_sprite.rect.width / 2)
                                                entity.vel_x = normalized * max_deviation
                                    else:
                                        entity.vel_y *= -1

                        elif action_type == "respawn":
                            action_targets = action.get("targets", [])
                            action_position = action.get("pos", None)
                            action_random_position = action.get("random_position", False)

                            entities_to_respawn = []

                            if action_targets:
                                for target in action_targets:
                                    entity = self.entities_by_name.get(target)
                                    if entity:
                                        entities_to_respawn.append(entity)

                            else:
                                entities_to_respawn = triggered_entities


                            for entity in entities_to_respawn:
                                if action_position is not None:
                                    pos_w = self.cell_w * action_position[0]
                                    pos_h = self.cell_h * action_position[1]

                                elif action_random_position:
                                    safe_grid = self.get_safe_random_positions()

                                    pos_w = self.cell_w * safe_grid[0]
                                    pos_h = self.cell_h * safe_grid[1]

                                else:
                                    pos_w = 0
                                    pos_h = 0

                                entity.rect.x = pos_w
                                entity.rect.y = pos_h
                                entity.vel_x = random.randint(10, 20)
                                entity.vel_y = random.randint(10, 20)

                                if not entity.alive():
                                    self.all_sprites.add(entity)

                                    group_name = entity.group
                                    if group_name in self.sprite_groups:
                                        self.sprite_groups[group_name].add(entity)


                        elif action_type == "damage":
                            action_targets = action.get("targets", [])
                            action_value = action.get("value", 1)

                            if action_targets:
                                for target in action_targets:
                                    if target in self.players and self.players[target]["lives"] is not None:
                                        self.players[target]["lives"] -= action_value

                        elif action_type == "destroy":
                            action_targets = action.get("targets", [])

                            if action_targets:
                                for target in action_targets:
                                    if target == "hit_1":
                                        for entity in triggered_entities:
                                            pygame.sprite.Sprite.kill(entity)
                                            self.entities_by_name.pop(entity.name, None)

                                    elif target == "hit_2":
                                        for entity in triggered_entities:
                                            hit_sprites = collision_pairs.get(entity, [])
                                            for hit_sprite in hit_sprites:
                                                pygame.sprite.Sprite.kill(hit_sprite)
                                                self.entities_by_name.pop(hit_sprite.name, None)

                                    else:
                                        entity = self.entities_by_name.get(target)
                                        if entity:
                                            pygame.sprite.Sprite.kill(entity)
                                            self.entities_by_name.pop(entity.name, None)

                        elif action_type == "add_score":
                            action_targets = action.get("targets", [])
                            action_value = action.get("value", 1)

                            if action_targets:
                                for target in action_targets:
                                    if target in self.players:
                                        self.players[target]["score"] += action_value

                        elif action_type == "sound":
                            sound_effect_path = action.get("sound_effect", None)

                            if sound_effect_path:
                                try:
                                    sound_effect = self.sound_effects.get(sound_effect_path)
                                    if sound_effect is None:
                                        sound_effect = pygame.mixer.Sound(sound_effect_path)
                                        self.sound_effects[sound_effect_path] = sound_effect
                                    sound_effect.play()
                                except (pygame.error, FileNotFoundError, OSError) as exc:
                                    print(f"AUDIO: Hiba a hangeffekt lejátszásakor ({sound_effect_path}): {exc}")

                        elif action_type == "spawn":
                            template_name = action.get("template")
                            pos = action.get("pos", [0, 0])
                            velocity = action.get("velocity", [0, 0])

                            origin_name = action.get("origin", None)
                            direction = action.get("direction", None)

                            template_data = self.templates.get(template_name)

                            if template_data:
                                spawned_data = copy.deepcopy(template_data)
                                unique_id = str(time.time()) + str(random.randint(0, 1000))
                                spawned_data['name'] = f"{template_name}_{unique_id}"

                                new_entity = Entity(self, spawned_data, self.cell_w, self.cell_h)

                                if origin_name:
                                    origin_entity = self.entities_by_name.get(origin_name)

                                    if origin_entity:
                                        if direction == "up":
                                            new_entity.rect.bottom = origin_entity.rect.top
                                            new_entity.rect.centerx = origin_entity.rect.centerx
                                        elif direction == "down":
                                            new_entity.rect.top = origin_entity.rect.bottom
                                            new_entity.rect.centerx = origin_entity.rect.centerx
                                        elif direction == "left":
                                            new_entity.rect.right = origin_entity.rect.left
                                            new_entity.rect.centery = origin_entity.rect.centery
                                        elif direction == "right":
                                            new_entity.rect.left = origin_entity.rect.right
                                            new_entity.rect.centery = origin_entity.rect.centery
                                    else:
                                        print(f"HIBA: Nem található '{origin_name}' nevű entitás a spawn-hoz!")

                                else:
                                    if isinstance(pos[0], (list, tuple)):
                                        min_x, max_x = min(pos[0][0], pos[1][0]), max(pos[0][0], pos[1][0])
                                        min_y, max_y = min(pos[0][1], pos[1][1]), max(pos[0][1], pos[1][1])

                                        spawn_x = random.randint(min_x, max_x) if min_x != max_x else min_x
                                        spawn_y = random.randint(min_y, max_y) if min_y != max_y else min_y
                                    else:
                                        spawn_x = pos[0]
                                        spawn_y = pos[1]

                                    new_entity.rect.x = spawn_x * self.cell_w
                                    new_entity.rect.y = spawn_y * self.cell_h

                                new_entity.vel_x = velocity[0]
                                new_entity.vel_y = velocity[1]

                                self.all_sprites.add(new_entity)
                                self.entities_by_name[new_entity.name] = new_entity

                                group_name = new_entity.group
                                if group_name:
                                    if group_name not in self.sprite_groups:
                                        self.sprite_groups[group_name] = pygame.sprite.Group()
                                    self.sprite_groups[group_name].add(new_entity)

                        elif action_type == "flip":
                            action_targets = action.get("targets", [])
                            flip_axis = action.get("axis", "x")

                            entities_to_flip = []

                            if action_targets:
                                for target in action_targets:
                                    if target in self.entities_by_name:
                                        entities_to_flip.append(self.entities_by_name[target])
                                    elif target in self.sprite_groups:
                                        entities_to_flip.extend(self.sprite_groups[target].sprites())

                            else:
                                entities_to_flip = triggered_entities

                            for entity in entities_to_flip:
                                if hasattr(entity, 'flip_entity'):
                                    do_x = flip_axis in ["x", "both"]
                                    do_y = flip_axis in ["y", "both"]
                                    entity.flip_entity(do_x, do_y)

        except Exception as exc:
            print(f"RULE PROCESSOR ERROR: Hibás szabály a YAML-ben! Részletek: {exc}")
            self.msg_popup("RULE ERROR", [80, 140, 255], "Error in game rules!")
            self.playing = False
            self.is_game_selected = False
            self.curr_menu = self.game_selector



    def get_safe_random_positions(self):  ##TODO: fix overlapping if object size > [1, 1]
        max_grid_w = self.map_size[0]
        max_grid_h = self.map_size[1]

        free_grids = set()
        for x in range(max_grid_w):
            for y in range(max_grid_h):
                free_grids.add((x, y))

        for entity in self.all_sprites:
            start_x = int(entity.rect.left // self.cell_w)
            end_x = int((entity.rect.right - 1) // self.cell_w)
            start_y = int(entity.rect.top // self.cell_h)
            end_y = int((entity.rect.bottom - 1) // self.cell_h)

            if entity.type == "kinematic":
                if "x" in entity.constraints:
                    for x in range(max_grid_w):
                        for y in range(start_y, end_y + 1):
                            free_grids.discard((x, y))

                elif "y" in entity.constraints:
                    for y in range(max_grid_h):
                        for x in range(start_x, end_x + 1):
                            free_grids.discard((x, y))

            else:
                for x in range(start_x, end_x + 1):
                    for y in range(start_y, end_y + 1):
                        free_grids.discard((x, y))

        if free_grids:
            return random.choice(list(free_grids))
        else:
            return int(max_grid_w / 2), int(max_grid_h / 2)
