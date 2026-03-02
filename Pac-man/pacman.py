from array import array
import math
import random
from dataclasses import dataclass
from typing import Dict, List, Set, Tuple

try:
    import pygame
except ImportError as exc:
    raise SystemExit("Pygame is required. Install it with: pip install pygame") from exc


Direction = Tuple[int, int]
Cell = Tuple[int, int]

TILE_SIZE = 32
HUD_HEIGHT = 96
FPS = 144
MAX_FRAME_TIME = 1 / 45

PLAYER_SPEED = 172
ENEMY_SPEED = 142
FRIGHTENED_ENEMY_SPEED = 108
PLAYER_RADIUS = 13
ENEMY_RADIUS = 13
STARTING_LIVES = 3
FRIGHTENED_DURATION = 6.0
POWER_PELLET_SCORE = 50
GHOST_SCORE_VALUES = (200, 400, 800, 1600)
GHOST_EAT_PAUSE = 0.3
FRIGHTENED_FLASH_TIME = 1.5
FRIGHTENED_FLASH_INTERVAL_MS = 120
FLOATING_SCORE_DURATION = 0.9
FLOATING_SCORE_RISE = 28
PLAYER_DEATH_PAUSE = 0.55
RESPAWN_READY_PAUSE = 0.75
ROUND_START_READY_PAUSE = 1.0
GHOST_RESPAWN_DELAY = 0.7
SCREEN_SHAKE_DECAY = 14.0
GHOST_EAT_SHAKE = 4.5
PLAYER_HIT_SHAKE = 8.0
PLAYER_TRAIL_INTERVAL = 0.045
PLAYER_TRAIL_DURATION = 0.24
SOUND_SAMPLE_RATE = 22050
LEVEL_SPEED_STEP = 7
LEVEL_MAX_SPEED_BONUS = 28

TURN_TOLERANCE = 4.0
MOVE_STEP = 0.75

DIR_NONE = (0, 0)
DIR_LEFT = (-1, 0)
DIR_RIGHT = (1, 0)
DIR_UP = (0, -1)
DIR_DOWN = (0, 1)
CARDINAL_DIRECTIONS = (DIR_LEFT, DIR_RIGHT, DIR_UP, DIR_DOWN)

KEY_TO_DIRECTION = {
    pygame.K_LEFT: DIR_LEFT,
    pygame.K_a: DIR_LEFT,
    pygame.K_RIGHT: DIR_RIGHT,
    pygame.K_d: DIR_RIGHT,
    pygame.K_UP: DIR_UP,
    pygame.K_w: DIR_UP,
    pygame.K_DOWN: DIR_DOWN,
    pygame.K_s: DIR_DOWN,
}

MAZE_LAYOUT = [
    "#####################",
    "#o........#........o#",
    "#.###.###.#.###.###.#",
    "#...................#",
    "#.###.#.#####.#.###.#",
    "#.....#...#...#.....#",
    "#.###.#.#####.#.###.#",
    "#.....#.......#.....#",
    "#.###.# ## ## #.###.#",
    "#.....# #   # #.....#",
    "#.###.# # G # #.###.#",
    "#.....# ##### #.....#",
    "#.###.#..###..#.###.#",
    "#o........P........o#",
    "#.###.#.#####.#.###.#",
    "#.....#...#...#.....#",
    "#.###.###.#.###.###.#",
    "#o........#........o#",
    "#####################",
]

MAP_COLUMNS = len(MAZE_LAYOUT[0])
MAP_ROWS = len(MAZE_LAYOUT)
BOARD_WIDTH = MAP_COLUMNS * TILE_SIZE
BOARD_HEIGHT = MAP_ROWS * TILE_SIZE

WINDOW_WIDTH = BOARD_WIDTH
WINDOW_HEIGHT = BOARD_HEIGHT + HUD_HEIGHT

BACKGROUND_COLOR = (4, 7, 20)
HUD_COLOR = (9, 14, 36)
HUD_LINE_COLOR = (34, 70, 140)
BOARD_COLOR = (6, 11, 30)
WALL_FILL = (8, 44, 210)
WALL_GLOW = (86, 180, 255)
PELLET_COLOR = (255, 210, 120)
POWER_PELLET_COLOR = (255, 255, 255)
PLAYER_COLOR = (255, 224, 0)
ENEMY_COLORS = (
    (240, 70, 90),
    (70, 210, 255),
    (255, 145, 65),
)
FRIGHTENED_ENEMY_COLOR = (92, 126, 255)
FRIGHTENED_ENEMY_FLASH_COLOR = (245, 245, 255)
TEXT_COLOR = (235, 240, 255)
SUBTEXT_COLOR = (160, 178, 230)
OVERLAY_COLOR = (3, 5, 16, 195)
FLOATING_SCORE_COLOR = (255, 255, 255)
FLOATING_SCORE_SHADOW = (24, 32, 64)
POWER_BAR_BG = (24, 36, 84)
POWER_BAR_FILL = (102, 164, 255)
PLAYER_TRAIL_COLOR = (255, 214, 84)


@dataclass
class Actor:
    position: pygame.Vector2
    direction: Direction
    facing: Direction
    requested_direction: Direction
    speed: float
    radius: int
    color: Tuple[int, int, int]
    frightened_locked: bool = False
    spawn_timer: float = 0.0


@dataclass
class FloatingScore:
    position: pygame.Vector2
    value: int
    elapsed: float = 0.0


@dataclass
class TrailDot:
    position: pygame.Vector2
    radius: int
    elapsed: float = 0.0


def parse_maze(layout: List[str]) -> Tuple[Set[Cell], Set[Cell], Set[Cell], Cell, Cell]:
    walls: Set[Cell] = set()
    dots: Set[Cell] = set()
    power_pellets: Set[Cell] = set()
    player_start = (1, 1)
    enemy_start = (MAP_COLUMNS - 2, MAP_ROWS - 2)

    expected_width = len(layout[0])
    for row, line in enumerate(layout):
        if len(line) != expected_width:
            raise ValueError("Every maze row must have the same width.")

        for col, tile in enumerate(line):
            cell = (col, row)
            if tile == "#":
                walls.add(cell)
            elif tile == ".":
                dots.add(cell)
            elif tile == "o":
                power_pellets.add(cell)
            elif tile == "P":
                player_start = cell
            elif tile == "G":
                enemy_start = cell
            elif tile == " ":
                continue
            else:
                raise ValueError(f"Unsupported maze tile: {tile!r}")

    return walls, dots, power_pellets, player_start, enemy_start


WALLS, STARTING_DOTS, STARTING_POWER_PELLETS, PLAYER_START_CELL, ENEMY_START_CELL = parse_maze(MAZE_LAYOUT)
ACTIVE_PLAYER_START = PLAYER_START_CELL
ACTIVE_ENEMY_STARTS = (
    (ENEMY_START_CELL[0] - 1, ENEMY_START_CELL[1]),
    ENEMY_START_CELL,
    (ENEMY_START_CELL[0] + 1, ENEMY_START_CELL[1]),
)
ACTIVE_ENEMY_DIRECTIONS = (
    DIR_RIGHT,
    DIR_UP,
    DIR_LEFT,
)
GHOST_HOUSE_CELLS = {
    (col, row)
    for col in range(ENEMY_START_CELL[0] - 1, ENEMY_START_CELL[0] + 2)
    for row in range(ENEMY_START_CELL[1] - 1, ENEMY_START_CELL[1] + 1)
}
GHOST_HOUSE_EXIT_CELL = (ENEMY_START_CELL[0], ENEMY_START_CELL[1] - 2)


def cell_center(cell: Cell) -> pygame.Vector2:
    return pygame.Vector2(
        cell[0] * TILE_SIZE + TILE_SIZE / 2,
        HUD_HEIGHT + cell[1] * TILE_SIZE + TILE_SIZE / 2,
    )


def position_to_cell(position: pygame.Vector2) -> Cell:
    col = int(position.x // TILE_SIZE)
    row = int((position.y - HUD_HEIGHT) // TILE_SIZE)
    col = max(0, min(MAP_COLUMNS - 1, col))
    row = max(0, min(MAP_ROWS - 1, row))
    return col, row


def offset_cell(cell: Cell, direction: Direction) -> Cell:
    return cell[0] + direction[0], cell[1] + direction[1]


def is_walkable(cell: Cell) -> bool:
    col, row = cell
    if col < 0 or col >= MAP_COLUMNS or row < 0 or row >= MAP_ROWS:
        return False
    return cell not in WALLS


def is_at_cell_center(position: pygame.Vector2, cell: Cell) -> bool:
    return position.distance_to(cell_center(cell)) <= TURN_TOLERANCE


def can_snap_to_cell_center(actor: Actor, cell: Cell) -> bool:
    offset_to_center = cell_center(cell) - actor.position
    if offset_to_center.length_squared() > TURN_TOLERANCE * TURN_TOLERANCE:
        return False

    if actor.direction == DIR_NONE:
        return True

    travel_direction = pygame.Vector2(actor.direction)
    return offset_to_center.dot(travel_direction) >= 0


def snap_to_center(position: pygame.Vector2, cell: Cell) -> None:
    center = cell_center(cell)
    position.x = center.x
    position.y = center.y


def reverse_direction(direction: Direction) -> Direction:
    return -direction[0], -direction[1]


def ghost_score_for_chain(chain: int) -> int:
    index = min(max(chain - 1, 0), len(GHOST_SCORE_VALUES) - 1)
    return GHOST_SCORE_VALUES[index]


def get_level_enemy_speed(level: int) -> float:
    bonus = min(LEVEL_MAX_SPEED_BONUS, max(0, level - 1) * LEVEL_SPEED_STEP)
    return ENEMY_SPEED + bonus


def get_level_frightened_speed(level: int) -> float:
    bonus = min(LEVEL_MAX_SPEED_BONUS * 0.45, max(0, level - 1) * LEVEL_SPEED_STEP * 0.35)
    return FRIGHTENED_ENEMY_SPEED + bonus


def enemy_is_frightened(enemy: Actor, frightened_timer: float) -> bool:
    return frightened_timer > 0 and not enemy.frightened_locked and enemy.spawn_timer <= 0


def enemy_can_collide(enemy: Actor) -> bool:
    return enemy.spawn_timer <= 0


def unlock_enemy_frightened(enemies: List[Actor]) -> None:
    for enemy in enemies:
        enemy.frightened_locked = False


def trigger_frightened_turnaround(enemies: List[Actor]) -> None:
    for enemy in enemies:
        if enemy.direction == DIR_NONE:
            continue
        enemy.direction = reverse_direction(enemy.direction)
        enemy.facing = enemy.direction


def direction_angle(direction: Direction) -> float:
    if direction == DIR_NONE:
        direction = DIR_RIGHT
    return math.atan2(direction[1], direction[0])


def append_tone_samples(samples: array, frequency: float, duration: float, volume: float) -> None:
    sample_count = max(1, int(SOUND_SAMPLE_RATE * duration))
    fade_in = max(1, int(sample_count * 0.08))
    fade_out = max(1, int(sample_count * 0.18))

    for sample_index in range(sample_count):
        if frequency <= 0:
            sample_value = 0.0
        else:
            time_value = sample_index / SOUND_SAMPLE_RATE
            fundamental = math.sin(2 * math.pi * frequency * time_value)
            overtone = math.sin(2 * math.pi * frequency * 2 * time_value) * 0.35
            shimmer = math.sin(2 * math.pi * frequency * 3 * time_value) * 0.18
            sample_value = (fundamental + overtone + shimmer) / 1.53

        envelope = 1.0
        if sample_index < fade_in:
            envelope = sample_index / fade_in
        elif sample_index >= sample_count - fade_out:
            envelope = max(0.0, (sample_count - sample_index - 1) / fade_out)

        amplitude = int(max(-1.0, min(1.0, sample_value * volume * envelope)) * 32767)
        samples.append(amplitude)


def create_tone_sound(notes: List[Tuple[float, float, float]]) -> pygame.mixer.Sound:
    samples = array("h")
    for frequency, duration, volume in notes:
        append_tone_samples(samples, frequency, duration, volume)
    return pygame.mixer.Sound(buffer=samples.tobytes())


def load_sound_bank() -> Dict[str, pygame.mixer.Sound]:
    sounds: Dict[str, pygame.mixer.Sound] = {}

    try:
        if pygame.mixer.get_init() is None:
            pygame.mixer.init(frequency=SOUND_SAMPLE_RATE, size=-16, channels=1, buffer=256)
        pygame.mixer.set_num_channels(10)
    except pygame.error:
        return sounds

    try:
        sounds["pellet"] = create_tone_sound([(920, 0.03, 0.22), (1180, 0.02, 0.16)])
        sounds["power"] = create_tone_sound([(440, 0.05, 0.26), (660, 0.06, 0.22), (880, 0.04, 0.18)])
        sounds["ghost"] = create_tone_sound([(280, 0.05, 0.28), (420, 0.05, 0.26), (560, 0.04, 0.22)])
        sounds["death"] = create_tone_sound([(540, 0.07, 0.24), (420, 0.08, 0.22), (280, 0.1, 0.18)])
        sounds["ready"] = create_tone_sound([(520, 0.05, 0.18), (660, 0.05, 0.18), (820, 0.06, 0.2)])
    except pygame.error:
        sounds.clear()

    return sounds


def play_sound(sound_bank: Dict[str, pygame.mixer.Sound], name: str) -> None:
    sound = sound_bank.get(name)
    if sound is not None:
        sound.play()


def get_active_direction(keys: pygame.key.ScancodeWrapper) -> Direction:
    left = keys[pygame.K_LEFT] or keys[pygame.K_a]
    right = keys[pygame.K_RIGHT] or keys[pygame.K_d]
    up = keys[pygame.K_UP] or keys[pygame.K_w]
    down = keys[pygame.K_DOWN] or keys[pygame.K_s]

    if left and not right:
        return DIR_LEFT
    if right and not left:
        return DIR_RIGHT
    if up and not down:
        return DIR_UP
    if down and not up:
        return DIR_DOWN
    return DIR_NONE


def create_player() -> Actor:
    start_position = cell_center(ACTIVE_PLAYER_START)
    return Actor(
        position=start_position,
        direction=DIR_NONE,
        facing=DIR_RIGHT,
        requested_direction=DIR_NONE,
        speed=PLAYER_SPEED,
        radius=PLAYER_RADIUS,
        color=PLAYER_COLOR,
    )


def create_enemy(start_cell: Cell, color: Tuple[int, int, int], starting_direction: Direction) -> Actor:
    start_position = cell_center(start_cell)
    return Actor(
        position=start_position,
        direction=starting_direction,
        facing=starting_direction,
        requested_direction=DIR_NONE,
        speed=ENEMY_SPEED,
        radius=ENEMY_RADIUS,
        color=color,
    )


def create_enemies() -> List[Actor]:
    enemies: List[Actor] = []
    for start_cell, color, direction in zip(ACTIVE_ENEMY_STARTS, ENEMY_COLORS, ACTIVE_ENEMY_DIRECTIONS):
        enemies.append(create_enemy(start_cell, color, direction))
    return enemies


def respawn_enemy(enemy_index: int) -> Actor:
    enemy = create_enemy(
        ACTIVE_ENEMY_STARTS[enemy_index],
        ENEMY_COLORS[enemy_index],
        ACTIVE_ENEMY_DIRECTIONS[enemy_index],
    )
    enemy.spawn_timer = GHOST_RESPAWN_DELAY
    return enemy


def respawn_positions() -> Tuple[Actor, List[Actor]]:
    return create_player(), create_enemies()


def build_round_state(score: int, lives: int) -> Tuple[Actor, List[Actor], Set[Cell], Set[Cell], int, int, float]:
    dots = set(STARTING_DOTS)
    power_pellets = set(STARTING_POWER_PELLETS)
    dots.discard(ACTIVE_PLAYER_START)
    for enemy_start in ACTIVE_ENEMY_STARTS:
        dots.discard(enemy_start)
        power_pellets.discard(enemy_start)
    power_pellets.discard(ACTIVE_PLAYER_START)
    player, enemies = respawn_positions()
    return player, enemies, dots, power_pellets, score, lives, 0.0


def reset_game() -> Tuple[Actor, List[Actor], Set[Cell], Set[Cell], int, int, float]:
    return build_round_state(0, STARTING_LIVES)


def apply_player_turn(player: Actor, current_cell: Cell) -> None:
    if player.requested_direction != DIR_NONE:
        next_cell = offset_cell(current_cell, player.requested_direction)
        if is_walkable(next_cell):
            player.direction = player.requested_direction

    if player.direction != DIR_NONE:
        next_cell = offset_cell(current_cell, player.direction)
        if not is_walkable(next_cell):
            player.direction = DIR_NONE

    if player.direction != DIR_NONE:
        player.facing = player.direction


def choose_enemy_direction(enemy: Actor, player_position: pygame.Vector2, current_cell: Cell, frightened: bool) -> None:
    options = [direction for direction in CARDINAL_DIRECTIONS if is_walkable(offset_cell(current_cell, direction))]
    if not options:
        enemy.direction = DIR_NONE
        return

    if frightened:
        enemy.direction = random.choice(options)
        enemy.facing = enemy.direction
        return

    if enemy.direction != DIR_NONE and len(options) > 1:
        reverse = reverse_direction(enemy.direction)
        filtered = [direction for direction in options if direction != reverse]
        if filtered:
            options = filtered

    best_options: List[Direction] = []
    best_score = None
    target_position = cell_center(GHOST_HOUSE_EXIT_CELL) if current_cell in GHOST_HOUSE_CELLS else player_position

    for direction in options:
        next_position = cell_center(offset_cell(current_cell, direction))
        distance_score = (next_position - target_position).length_squared()

        better_choice = best_score is None
        if frightened:
            better_choice = better_choice or distance_score > best_score
        else:
            better_choice = better_choice or distance_score < best_score

        if better_choice:
            best_score = distance_score
            best_options = [direction]
        elif distance_score == best_score:
            best_options.append(direction)

    enemy.direction = random.choice(best_options)
    enemy.facing = enemy.direction


def advance_actor(actor: Actor, dt: float, center_logic) -> None:
    remaining_distance = actor.speed * dt

    while remaining_distance > 0:
        step = min(MOVE_STEP, remaining_distance)
        current_cell = position_to_cell(actor.position)

        if can_snap_to_cell_center(actor, current_cell):
            snap_to_center(actor.position, current_cell)
            center_logic(actor, current_cell)

        if actor.direction == DIR_NONE:
            break

        actor.position.x += actor.direction[0] * step
        actor.position.y += actor.direction[1] * step
        remaining_distance -= step


def update_player(player: Actor, dt: float) -> None:
    advance_actor(player, dt, apply_player_turn)


def update_enemy(enemy: Actor, player: Actor, dt: float, frightened: bool, normal_speed: float, frightened_speed: float) -> None:
    if enemy.spawn_timer > 0:
        enemy.spawn_timer = max(0.0, enemy.spawn_timer - dt)
        return

    enemy.speed = frightened_speed if frightened else normal_speed

    def enemy_center_logic(active_enemy: Actor, current_cell: Cell) -> None:
        choose_enemy_direction(active_enemy, player.position, current_cell, frightened)

        if active_enemy.direction != DIR_NONE:
            next_cell = offset_cell(current_cell, active_enemy.direction)
            if not is_walkable(next_cell):
                active_enemy.direction = DIR_NONE

    advance_actor(enemy, dt, enemy_center_logic)


def collect_pickups(player: Actor, dots: Set[Cell], power_pellets: Set[Cell]) -> Tuple[int, bool, bool]:
    current_cell = position_to_cell(player.position)
    score_gain = 0
    ate_dot = False
    activated_power = False

    if current_cell in dots:
        dots.remove(current_cell)
        score_gain += 10
        ate_dot = True
    if current_cell in power_pellets:
        power_pellets.remove(current_cell)
        score_gain += POWER_PELLET_SCORE
        activated_power = True

    return score_gain, ate_dot, activated_power


def update_floating_scores(floating_scores: List[FloatingScore], dt: float) -> None:
    active_scores: List[FloatingScore] = []
    for floating_score in floating_scores:
        floating_score.elapsed += dt
        if floating_score.elapsed < FLOATING_SCORE_DURATION:
            active_scores.append(floating_score)
    floating_scores[:] = active_scores


def update_player_trails(player_trails: List[TrailDot], dt: float) -> None:
    active_trails: List[TrailDot] = []
    for trail in player_trails:
        trail.elapsed += dt
        if trail.elapsed < PLAYER_TRAIL_DURATION:
            active_trails.append(trail)
    player_trails[:] = active_trails


def draw_hud(
    surface: pygame.Surface,
    score_font: pygame.font.Font,
    small_font: pygame.font.Font,
    score: int,
    food_left: int,
    lives: int,
    frightened_timer: float,
    level: int,
) -> None:
    hud_rect = pygame.Rect(0, 0, WINDOW_WIDTH, HUD_HEIGHT)
    pygame.draw.rect(surface, HUD_COLOR, hud_rect)
    pygame.draw.line(surface, HUD_LINE_COLOR, (0, HUD_HEIGHT - 2), (WINDOW_WIDTH, HUD_HEIGHT - 2), 2)

    score_label = score_font.render(f"Score: {score}", True, TEXT_COLOR)
    food_label = small_font.render(f"Food left: {food_left}", True, SUBTEXT_COLOR)
    lives_label = small_font.render(f"Lives: {lives}", True, SUBTEXT_COLOR)
    level_label = small_font.render(f"Level: {level}", True, SUBTEXT_COLOR)
    power_status = "Power: ON" if frightened_timer > 0 else "Power: OFF"
    power_label = small_font.render(power_status, True, TEXT_COLOR if frightened_timer > 0 else SUBTEXT_COLOR)
    help_label = small_font.render("SPACE = restart  |  ESC = quit", True, SUBTEXT_COLOR)

    surface.blit(score_label, (18, 14))
    surface.blit(power_label, (WINDOW_WIDTH - power_label.get_width() - 18, 14))
    surface.blit(food_label, (18, 52))
    surface.blit(lives_label, (170, 52))
    surface.blit(level_label, (290, 52))

    power_bar_rect = pygame.Rect(WINDOW_WIDTH - 210, 52, 192, 12)
    pygame.draw.rect(surface, POWER_BAR_BG, power_bar_rect, border_radius=6)
    if frightened_timer > 0:
        fill_ratio = max(0.0, min(1.0, frightened_timer / FRIGHTENED_DURATION))
        fill_width = max(6, round((power_bar_rect.width - 4) * fill_ratio))
        fill_rect = pygame.Rect(power_bar_rect.x + 2, power_bar_rect.y + 2, fill_width, power_bar_rect.height - 4)
        pygame.draw.rect(surface, POWER_BAR_FILL, fill_rect, border_radius=4)

    surface.blit(help_label, ((WINDOW_WIDTH - help_label.get_width()) // 2, 72))


def draw_maze(surface: pygame.Surface) -> None:
    board_rect = pygame.Rect(0, HUD_HEIGHT, BOARD_WIDTH, BOARD_HEIGHT)
    pygame.draw.rect(surface, BOARD_COLOR, board_rect)

    for col in range(MAP_COLUMNS + 1):
        x = col * TILE_SIZE
        pygame.draw.line(surface, (12, 18, 42), (x, HUD_HEIGHT), (x, WINDOW_HEIGHT), 1)
    for row in range(MAP_ROWS + 1):
        y = HUD_HEIGHT + row * TILE_SIZE
        pygame.draw.line(surface, (12, 18, 42), (0, y), (WINDOW_WIDTH, y), 1)

    for wall in WALLS:
        wall_rect = pygame.Rect(
            wall[0] * TILE_SIZE,
            HUD_HEIGHT + wall[1] * TILE_SIZE,
            TILE_SIZE,
            TILE_SIZE,
        )
        pygame.draw.rect(surface, WALL_FILL, wall_rect)

    for wall in WALLS:
        col, row = wall
        tile_left = col * TILE_SIZE
        tile_top = HUD_HEIGHT + row * TILE_SIZE
        tile_right = tile_left + TILE_SIZE - 1
        tile_bottom = tile_top + TILE_SIZE - 1

        if (col, row - 1) not in WALLS:
            pygame.draw.line(surface, WALL_GLOW, (tile_left, tile_top), (tile_right, tile_top), 2)
        if (col, row + 1) not in WALLS:
            pygame.draw.line(surface, WALL_GLOW, (tile_left, tile_bottom), (tile_right, tile_bottom), 2)
        if (col - 1, row) not in WALLS:
            pygame.draw.line(surface, WALL_GLOW, (tile_left, tile_top), (tile_left, tile_bottom), 2)
        if (col + 1, row) not in WALLS:
            pygame.draw.line(surface, WALL_GLOW, (tile_right, tile_top), (tile_right, tile_bottom), 2)


def draw_dots(surface: pygame.Surface, dots: Set[Cell], power_pellets: Set[Cell]) -> None:
    for dot in dots:
        center = cell_center(dot)
        pygame.draw.circle(surface, PELLET_COLOR, (round(center.x), round(center.y)), 4)

    for power_pellet in power_pellets:
        center = cell_center(power_pellet)
        glow_radius = 9 + int((math.sin(pygame.time.get_ticks() * 0.01) + 1) * 1.5)
        pygame.draw.circle(surface, (80, 110, 190), (round(center.x), round(center.y)), glow_radius)
        pygame.draw.circle(surface, POWER_PELLET_COLOR, (round(center.x), round(center.y)), 7)


def draw_player(surface: pygame.Surface, player: Actor, death_progress: float = 0.0) -> None:
    center = (round(player.position.x), round(player.position.y))
    pulse = (math.sin(pygame.time.get_ticks() * 0.02) + 1) / 2
    death_progress = max(0.0, min(1.0, death_progress))

    if death_progress > 0:
        radius = max(1, round(player.radius * (1 - death_progress * 0.8)))
        body_color = (
            255,
            max(120, round(224 - death_progress * 104)),
            max(0, round(60 - death_progress * 60)),
        )
        mouth_angle = min(math.pi, 0.25 + death_progress * 2.8)
    else:
        radius = max(1, round(player.radius + 1 + pulse * 0.5))
        body_color = player.color
        mouth_angle = 0.18 + pulse * 0.45

    glow_radius = radius + 3
    pygame.draw.circle(surface, (120, 100, 0), center, glow_radius)
    pygame.draw.circle(surface, body_color, center, radius)
    facing_angle = direction_angle(player.facing)

    upper = (
        center[0] + math.cos(facing_angle + mouth_angle) * radius,
        center[1] + math.sin(facing_angle + mouth_angle) * radius,
    )
    lower = (
        center[0] + math.cos(facing_angle - mouth_angle) * radius,
        center[1] + math.sin(facing_angle - mouth_angle) * radius,
    )
    pygame.draw.polygon(surface, BOARD_COLOR, [center, upper, lower])

    if death_progress >= 0.75:
        return

    eye_position = (
        center[0] + math.cos(facing_angle + math.pi / 2) * 4,
        center[1] + math.sin(facing_angle + math.pi / 2) * 4,
    )
    pygame.draw.circle(surface, (20, 20, 20), (round(eye_position[0]), round(eye_position[1])), 2)


def draw_player_trails(surface: pygame.Surface, player_trails: List[TrailDot]) -> None:
    if not player_trails:
        return

    trail_surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
    for trail in player_trails:
        progress = min(1.0, trail.elapsed / PLAYER_TRAIL_DURATION)
        alpha = max(0, round(135 * (1 - progress)))
        radius = max(2, round(trail.radius * (1 - progress * 0.45)))
        center = (round(trail.position.x), round(trail.position.y))
        pygame.draw.circle(trail_surface, (*PLAYER_TRAIL_COLOR, alpha), center, radius)

    surface.blit(trail_surface, (0, 0))


def draw_enemy(surface: pygame.Surface, enemy: Actor, frightened_timer: float) -> None:
    center_x = round(enemy.position.x)
    center_y = round(enemy.position.y)
    frightened = frightened_timer > 0
    if frightened and frightened_timer <= FRIGHTENED_FLASH_TIME:
        flash_on = (pygame.time.get_ticks() // FRIGHTENED_FLASH_INTERVAL_MS) % 2 == 0
        body_color = FRIGHTENED_ENEMY_FLASH_COLOR if flash_on else FRIGHTENED_ENEMY_COLOR
    elif frightened:
        body_color = FRIGHTENED_ENEMY_COLOR
    else:
        body_color = enemy.color

    head_center = (center_x, center_y - 3)
    pygame.draw.circle(surface, body_color, head_center, enemy.radius)
    body_rect = pygame.Rect(center_x - enemy.radius, center_y - 3, enemy.radius * 2, enemy.radius + 6)
    pygame.draw.rect(surface, body_color, body_rect)

    for index in range(3):
        foot_x = center_x - enemy.radius + 4 + index * enemy.radius
        pygame.draw.circle(surface, body_color, (foot_x, center_y + enemy.radius + 1), 5)

    if enemy.spawn_timer > 0:
        pulse = (math.sin(pygame.time.get_ticks() * 0.03) + 1) / 2
        shield_radius = enemy.radius + 4 + round(pulse * 2)
        pygame.draw.circle(surface, (255, 255, 255), (center_x, center_y), shield_radius, 1)

    if frightened:
        for sign in (-1, 1):
            eye_rect = pygame.Rect(center_x + sign * 5 - 2, center_y - 9, 4, 4)
            pygame.draw.rect(surface, (255, 255, 255), eye_rect, border_radius=1)

        mouth_color = (175, 45, 45) if body_color == FRIGHTENED_ENEMY_FLASH_COLOR else (235, 235, 255)
        mouth_points = [
            (center_x - 8, center_y + 7),
            (center_x - 5, center_y + 4),
            (center_x - 2, center_y + 7),
            (center_x + 1, center_y + 4),
            (center_x + 4, center_y + 7),
            (center_x + 7, center_y + 4),
        ]
        pygame.draw.lines(surface, mouth_color, False, mouth_points, 2)
        return

    eye_base_y = center_y - 5
    offset_x = 5
    look_x = enemy.facing[0] * 2
    look_y = enemy.facing[1] * 2
    for sign in (-1, 1):
        eye_x = center_x + sign * offset_x
        pygame.draw.circle(surface, (255, 255, 255), (eye_x, eye_base_y), 4)
        pygame.draw.circle(surface, (20, 30, 90), (eye_x + look_x, eye_base_y + look_y), 2)


def draw_floating_scores(surface: pygame.Surface, font: pygame.font.Font, floating_scores: List[FloatingScore]) -> None:
    for floating_score in floating_scores:
        progress = min(1.0, floating_score.elapsed / FLOATING_SCORE_DURATION)
        eased_progress = 1 - (1 - progress) * (1 - progress)
        y_offset = FLOATING_SCORE_RISE * eased_progress
        alpha = max(0, round(255 * (1 - progress)))
        label_text = f"+{floating_score.value}"

        shadow_label = font.render(label_text, True, FLOATING_SCORE_SHADOW)
        shadow_label.set_alpha(alpha)
        shadow_rect = shadow_label.get_rect(
            center=(round(floating_score.position.x) + 2, round(floating_score.position.y - y_offset) + 2)
        )
        surface.blit(shadow_label, shadow_rect)

        label = font.render(label_text, True, FLOATING_SCORE_COLOR)
        label.set_alpha(alpha)
        label_rect = label.get_rect(center=(round(floating_score.position.x), round(floating_score.position.y - y_offset)))
        surface.blit(label, label_rect)


def draw_centered_text(surface: pygame.Surface, font: pygame.font.Font, text: str, y: int, color: Tuple[int, int, int]) -> None:
    label = font.render(text, True, color)
    label_rect = label.get_rect(center=(WINDOW_WIDTH // 2, y))
    surface.blit(label, label_rect)


def draw_overlay(surface: pygame.Surface, title_font: pygame.font.Font, body_font: pygame.font.Font, title: str, lines: List[str]) -> None:
    overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
    overlay.fill(OVERLAY_COLOR)
    surface.blit(overlay, (0, 0))

    draw_centered_text(surface, title_font, title, WINDOW_HEIGHT // 2 - 72, TEXT_COLOR)
    start_y = WINDOW_HEIGHT // 2 - 8
    for index, line in enumerate(lines):
        draw_centered_text(surface, body_font, line, start_y + index * 34, SUBTEXT_COLOR)


def restart_round() -> Tuple[Actor, List[Actor], Set[Cell], Set[Cell], int, int, float, str]:
    player, enemies, dots, power_pellets, score, lives, frightened_timer = reset_game()
    return player, enemies, dots, power_pellets, score, lives, frightened_timer, "playing"


def main() -> None:
    pygame.mixer.pre_init(SOUND_SAMPLE_RATE, -16, 1, 256)
    pygame.init()
    screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
    pygame.display.set_caption("Smooth Pac-Man")
    clock = pygame.time.Clock()
    scene_surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))

    title_font = pygame.font.SysFont("trebuchetms", 48, bold=True)
    body_font = pygame.font.SysFont("trebuchetms", 24)
    score_font = pygame.font.SysFont("consolas", 28, bold=True)
    small_font = pygame.font.SysFont("consolas", 20)
    popup_font = pygame.font.SysFont("consolas", 26, bold=True)
    sound_bank = load_sound_bank()

    player, enemies, dots, power_pellets, score, lives, frightened_timer = reset_game()
    level = 1
    game_state = "playing"
    floating_scores: List[FloatingScore] = []
    player_trails: List[TrailDot] = []
    ghost_chain = 0
    freeze_timer = 0.0
    death_reset_timer = 0.0
    respawn_ready_timer = ROUND_START_READY_PAUSE
    pending_game_over = False
    screen_shake = 0.0
    trail_emit_timer = 0.0
    running = True
    play_sound(sound_bank, "ready")

    while running:
        dt = min(clock.tick(FPS) / 1000, MAX_FRAME_TIME)
        screen_shake = max(0.0, screen_shake - dt * SCREEN_SHAKE_DECAY)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_SPACE:
                    player, enemies, dots, power_pellets, score, lives, frightened_timer, game_state = restart_round()
                    level = 1
                    floating_scores.clear()
                    player_trails.clear()
                    ghost_chain = 0
                    freeze_timer = 0.0
                    death_reset_timer = 0.0
                    respawn_ready_timer = ROUND_START_READY_PAUSE
                    pending_game_over = False
                    screen_shake = 0.0
                    trail_emit_timer = 0.0
                    play_sound(sound_bank, "ready")
                elif event.key == pygame.K_RETURN:
                    if game_state == "win":
                        level += 1
                        player, enemies, dots, power_pellets, score, lives, frightened_timer = build_round_state(score, lives)
                        game_state = "playing"
                        floating_scores.clear()
                        player_trails.clear()
                        ghost_chain = 0
                        freeze_timer = 0.0
                        death_reset_timer = 0.0
                        respawn_ready_timer = ROUND_START_READY_PAUSE
                        pending_game_over = False
                        screen_shake = 0.0
                        trail_emit_timer = 0.0
                        play_sound(sound_bank, "ready")
                    else:
                        player, enemies, dots, power_pellets, score, lives, frightened_timer, game_state = restart_round()
                        level = 1
                        floating_scores.clear()
                        player_trails.clear()
                        ghost_chain = 0
                        freeze_timer = 0.0
                        death_reset_timer = 0.0
                        respawn_ready_timer = ROUND_START_READY_PAUSE
                        pending_game_over = False
                        screen_shake = 0.0
                        trail_emit_timer = 0.0
                        play_sound(sound_bank, "ready")

        keys = pygame.key.get_pressed()
        active_direction = get_active_direction(keys)
        update_floating_scores(floating_scores, dt)
        update_player_trails(player_trails, dt)

        if active_direction != DIR_NONE:
            if game_state == "win":
                level += 1
                player, enemies, dots, power_pellets, score, lives, frightened_timer = build_round_state(score, lives)
                game_state = "playing"
                floating_scores.clear()
                player_trails.clear()
                ghost_chain = 0
                freeze_timer = 0.0
                death_reset_timer = 0.0
                respawn_ready_timer = ROUND_START_READY_PAUSE
                pending_game_over = False
                screen_shake = 0.0
                trail_emit_timer = 0.0
                play_sound(sound_bank, "ready")
            if game_state == "playing":
                player.requested_direction = active_direction

        if death_reset_timer > 0:
            death_reset_timer = max(0.0, death_reset_timer - dt)
            if death_reset_timer == 0:
                if pending_game_over:
                    game_state = "game_over"
                    pending_game_over = False
                else:
                    player, enemies = respawn_positions()
                    respawn_ready_timer = RESPAWN_READY_PAUSE
                    play_sound(sound_bank, "ready")
        elif respawn_ready_timer > 0:
            respawn_ready_timer = max(0.0, respawn_ready_timer - dt)
        elif freeze_timer > 0:
            freeze_timer = max(0.0, freeze_timer - dt)
        elif game_state == "playing":
            frightened_timer = max(0.0, frightened_timer - dt)
            if frightened_timer == 0:
                ghost_chain = 0

            if player.direction != DIR_NONE:
                trail_emit_timer -= dt
                while trail_emit_timer <= 0:
                    player_trails.append(TrailDot(player.position.copy(), max(4, player.radius - 4)))
                    trail_emit_timer += PLAYER_TRAIL_INTERVAL
            else:
                trail_emit_timer = 0.0

            update_player(player, dt)
            score_gain, ate_dot, activated_power = collect_pickups(player, dots, power_pellets)
            score += score_gain
            if activated_power:
                frightened_timer = FRIGHTENED_DURATION
                ghost_chain = 0
                unlock_enemy_frightened(enemies)
                trigger_frightened_turnaround(enemies)
                play_sound(sound_bank, "power")
            elif ate_dot:
                play_sound(sound_bank, "pellet")

            level_enemy_speed = get_level_enemy_speed(level)
            level_frightened_speed = get_level_frightened_speed(level)

            for enemy in enemies:
                update_enemy(
                    enemy,
                    player,
                    dt,
                    enemy_is_frightened(enemy, frightened_timer),
                    level_enemy_speed,
                    level_frightened_speed,
                )

            if not dots and not power_pellets:
                game_state = "win"
            else:
                collided_enemies = []
                dangerous_collision = False
                for enemy_index, enemy in enumerate(enemies):
                    if not enemy_can_collide(enemy):
                        continue
                    collided = player.position.distance_to(enemy.position) <= player.radius + enemy.radius - 4
                    if not collided:
                        continue
                    if enemy_is_frightened(enemy, frightened_timer):
                        collided_enemies.append(enemy_index)
                    else:
                        dangerous_collision = True
                        break

                if dangerous_collision:
                    lives -= 1
                    frightened_timer = 0.0
                    ghost_chain = 0
                    freeze_timer = 0.0
                    floating_scores.clear()
                    death_reset_timer = PLAYER_DEATH_PAUSE
                    respawn_ready_timer = 0.0
                    pending_game_over = lives <= 0
                    player.direction = DIR_NONE
                    player.requested_direction = DIR_NONE
                    screen_shake = PLAYER_HIT_SHAKE
                    player_trails.clear()
                    trail_emit_timer = 0.0
                    play_sound(sound_bank, "death")
                elif collided_enemies:
                    for enemy_index in collided_enemies:
                        ghost_position = enemies[enemy_index].position.copy()
                        ghost_chain += 1
                        ghost_score = ghost_score_for_chain(ghost_chain)
                        score += ghost_score
                        floating_scores.append(FloatingScore(ghost_position, ghost_score))
                        enemies[enemy_index] = respawn_enemy(enemy_index)
                        enemies[enemy_index].frightened_locked = True
                    freeze_timer = GHOST_EAT_PAUSE
                    screen_shake = max(screen_shake, GHOST_EAT_SHAKE)
                    play_sound(sound_bank, "ghost")

        scene_surface.fill(BACKGROUND_COLOR)
        draw_hud(scene_surface, score_font, small_font, score, len(dots) + len(power_pellets), lives, frightened_timer, level)
        draw_maze(scene_surface)
        draw_dots(scene_surface, dots, power_pellets)
        draw_player_trails(scene_surface, player_trails)
        death_progress = 0.0
        if death_reset_timer > 0:
            death_progress = 1 - death_reset_timer / PLAYER_DEATH_PAUSE
        draw_player(scene_surface, player, death_progress)
        frightened_display_timer = frightened_timer if game_state == "playing" else 0.0
        for enemy in enemies:
            enemy_timer = frightened_display_timer if enemy_is_frightened(enemy, frightened_display_timer) else 0.0
            draw_enemy(scene_surface, enemy, enemy_timer)
        draw_floating_scores(scene_surface, popup_font, floating_scores)

        if death_reset_timer > 0 and game_state == "playing":
            draw_centered_text(scene_surface, body_font, "LIFE LOST", WINDOW_HEIGHT // 2 + 16, PELLET_COLOR)
        elif respawn_ready_timer > 0 and game_state == "playing":
            draw_centered_text(scene_surface, body_font, "READY!", WINDOW_HEIGHT // 2 + 16, PELLET_COLOR)

        if game_state == "game_over":
            draw_overlay(
                scene_surface,
                title_font,
                body_font,
                "GAME OVER",
                [
                    f"Final score: {score}",
                    f"You lost all {STARTING_LIVES} lives",
                    "Press SPACE or ENTER to start again",
                ],
            )
        elif game_state == "win":
            draw_overlay(
                scene_surface,
                title_font,
                body_font,
                "YOU WIN",
                [
                    f"Final score: {score}",
                    f"Level {level} cleared",
                    "Move or press ENTER for next level",
                    "Press SPACE for a new game",
                ],
            )

        shake_x = 0
        shake_y = 0
        if screen_shake > 0:
            shake_x = round(random.uniform(-screen_shake, screen_shake))
            shake_y = round(random.uniform(-screen_shake, screen_shake))

        screen.fill(BACKGROUND_COLOR)
        screen.blit(scene_surface, (shake_x, shake_y))
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
