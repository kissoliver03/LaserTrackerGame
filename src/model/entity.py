import os

import pygame

class Entity(pygame.sprite.Sprite):
    def __init__(self, game, data_dict, cell_w, cell_h):
        super().__init__()
        self.game = game

        self.name = data_dict.get('name', 'unknown')
        self.group = data_dict.get('group', None)
        self.type = data_dict.get('type', 'static')
        self.shape = data_dict.get('shape', 'rect')
        self.constraints = data_dict.get('constraints', [])

        grid_pos = data_dict.get('grid_pos', [0, 0])
        size = data_dict.get('size', [1, 1])

        width = max(1, int(size[0] * cell_w))
        height = max(1, int(size[1] * cell_h))
        x_pos = int(grid_pos[0] * cell_w)
        y_pos = int(grid_pos[1] * cell_h)

        model_path = data_dict.get('model', None)
        self.rotation = data_dict.get('rotation', 0)
        image_loaded = False

        if model_path:
            abs_model_path = os.path.abspath(model_path)

            try:
                model = pygame.image.load(abs_model_path).convert_alpha()

                is_tiled = data_dict.get("tile", False)

                if is_tiled:
                    tile_w = max(1, int(cell_w))
                    tile_h = max(1, int(cell_h))
                    self.image = pygame.Surface((width, height), pygame.SRCALPHA)
                    single_tile = pygame.transform.scale(model, (tile_w, tile_h))

                    for tile_x in range(0, width, tile_w):
                        for tile_y in range(0, height, tile_h):
                            self.image.blit(single_tile, (tile_x, tile_y))

                else:
                    self.image = pygame.transform.scale(model, (width, height))

                if self.rotation != 0:
                    self.image = pygame.transform.rotate(self.image, self.rotation)

                image_loaded = True

            except FileNotFoundError:
                image_loaded = False
                game_ref = getattr(self.game, 'game', self.game)
                if hasattr(game_ref, 'msg_popup'):
                    game_ref.msg_popup("MODEL ERROR", [80, 140, 255], f"Model not found: {model_path}")

            except pygame.error:
                image_loaded = False
                game_ref = getattr(self.game, 'game', self.game)
                if hasattr(game_ref, 'msg_popup'):
                    game_ref.msg_popup("MODEL ERROR", [80, 140, 255], f"Invalid model: {model_path}")

        if not image_loaded:
            self.image = pygame.Surface((width, height), pygame.SRCALPHA)

            if self.shape == 'rect':
                pygame.draw.rect(self.image, [255, 255, 255], [0,0, width, height])
            elif self.shape == 'circle':
                center_x = int(width / 2)
                center_y = int(height / 2)
                radius = int(min(width, height) / 2)
                pygame.draw.circle(self.image, [255, 255, 255], [center_x, center_y], radius)

        self.original_image = self.image.copy()
        self.is_flipped_x = False
        self.is_flipped_y = False

        self.rect = self.image.get_rect(topleft=(x_pos, y_pos))

        template_flip = data_dict.get('flip', None)
        if template_flip:
            do_x = template_flip in ["x", "both"]
            do_y = template_flip in ["y", "both"]
            self.flip_entity(do_x, do_y)

        velocity = data_dict.get('velocity', [0, 0])
        self.vel_x = velocity[0]
        self.vel_y = velocity[1]

        self.behavior = data_dict.get('behavior', None)
        self.path = data_dict.get('path', None)

        if self.path:
            if self.behavior == 'horizontal':
                self.min_limit = int(self.path[0] * cell_w)
                self.max_limit = int(self.path[1] * cell_w)

            elif self.behavior == 'vertical':
                self.min_limit = int(self.path[0] * cell_h)
                self.max_limit = int(self.path[1] * cell_h)

    def flip_entity(self, flip_x=True, flip_y=False):
        if flip_x:
            self.is_flipped_x = not self.is_flipped_x
        if flip_y:
            self.is_flipped_y = not self.is_flipped_y

        old_center = self.rect.center

        self.image = pygame.transform.flip(self.original_image, self.is_flipped_x, self.is_flipped_y)
        self.rect = self.image.get_rect(center=old_center)


    def update(self):
        if self.type in ['dynamic', 'kinematic']:
            self.rect.x += self.vel_x
            self.rect.y += self.vel_y

            if self.behavior == 'horizontal' and self.path:
                if self.rect.left <= self.min_limit:
                    self.rect.left = self.min_limit
                    self.vel_x *= -1

                elif self.rect.right >= self.max_limit:
                    self.rect.right = self.max_limit
                    self.vel_x *= -1

            elif self.behavior == 'vertical' and self.path:
                if self.rect.top <= self.min_limit:
                    self.rect.top = self.min_limit
                    self.vel_y *= -1
                
                elif self.rect.bottom >= self.max_limit:
                    self.rect.bottom = self.max_limit
                    self.vel_y *= -1