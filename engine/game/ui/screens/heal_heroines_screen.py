"""
heal_heroines_screen.py — Heal the Heroines auto-battler mini-game screen.

An auto-battler where 4 chosen heroines battle waves of enemies.
The player casts heal/shield spells to keep heroines alive.
"""
import math
import os
import random

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.screenmanager import Screen
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.widget import Widget
from kivy.uix.popup import Popup
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.graphics import Color, Rectangle, RoundedRectangle, Ellipse, Line
from kivy.core.image import Image as CoreImage

import game_assets
from sfx import SfxManager
from click_effect_burst import ClickEffectBurst, ClickEffectManager
from card_economy import get_currency
from heal_heroines_config import (
    TUTORIAL_OVERLAY_SECONDS, PAID_ENTRY_COST,
    WAVE_BASE_ENEMIES, WAVE_ENEMIES_INCREMENT,
    ENEMY_HP_SCALING, ENEMY_ATK_SCALING,
    MAGIC_ENEMIES_START_WAVE, BOSS_WAVES,
    BOSS_HP_MULTIPLIER, BOSS_ATK_MULTIPLIER, MAX_WAVE,
    HEROINE_Y_POSITIONS, ENEMY_AREA_X_RANGE, HEROINE_X_POSITION,
    HEROINE_STATS, ENEMY_TYPES, ENEMY_POOLS, SPELLS,
    HEROINE_ICON_SIZE, HEROINE_HEALTH_BAR_WIDTH, HEROINE_HEALTH_BAR_HEIGHT,
    HP_BAR_GREEN, HP_BAR_ORANGE, HP_BAR_YELLOW, HP_BAR_RED,
    ENEMY_HEALTH_BAR_WIDTH, ENEMY_HEALTH_BAR_HEIGHT, ENEMY_HP_BAR_BG,
    MELEE_PROJECTILE_COLOR, MAGIC_PROJECTILE_COLOR,
    SWITCH_PROJECTILE_COLOR, SWITCH_SWAP_POINT,
    PROJECTILE_SPEED, PROJECTILE_SIZE,
    ENEMY_BLOCK_SIZE, ENEMY_NAMES, REWARD_MILESTONES, HEROINE_NAMES,
    HEROINE_ABILITIES, ABILITY_RING_SIZE, ABILITY_RING_COLOR, ABILITY_RING_COOLDOWN,    ABILITY_ICON_SIZE, HEROINE_ABILITY_ICONS,
    LEVEL_UP_BONUS_PCT,
    ENEMY_POINT_VALUES, SPELL_UPGRADE_BASE_COST, SPELL_UPGRADE_COST_INCREMENT,
    SPELL_LEVEL_MIN_BONUS, SPELL_LEVEL_MAX_START,
    get_spell_image_path, get_enemy_image_path, get_heroine_idle_path,    get_ability_icon_path,
)
from heal_heroines_economy import (
    get_heal_game_stats, increment_heal_game_stat,
    update_heal_game_high_wave,
    can_afford_paid_entry, deduct_paid_entry, grant_milestone_rewards,
)
from game.ui.layouts.heal_heroines_layout import HEAL_HEROINES_LAYOUT


# ── Easing functions for projectile speed profiles ──
def _ease_progress(profile: str, t: float) -> float:
    """Map linear time t [0,1] to eased progress [0,1]."""
    t = max(0.0, min(1.0, t))
    if profile == "ramp_up":
        return t * t                         # quadratic ease-in
    elif profile == "jet":
        return t * t * t * t                 # quartic (slow then SUDDEN)
    elif profile == "slow_down":
        return 1.0 - (1.0 - t) * (1.0 - t)   # quadratic ease-out
    else:
        return t                             # constant / linear


# ============================================================================
# GAME LOGIC CLASSES
# ============================================================================


class HeroineUnit:
    """A heroine in the auto-battler."""

    def __init__(self, card_number: int, name: str, stats: tuple, pos_index: int):
        role, atk, atk_speed, hp, armor, dmg_type = stats
        self.card_number = card_number
        self.name = name
        self.role = role
        self.max_hp = float(hp)
        self.current_hp = float(hp)
        self._base_atk = float(atk) * random.uniform(0.95, 1.05)
        self.atk = self._base_atk
        self.atk_speed = float(atk_speed) * random.uniform(0.95, 1.05)
        self.armor = float(armor)
        self.dmg_type = dmg_type
        self.alive = True
        self.position_index = pos_index

        # Buffs / HoTs
        self.active_hots: list = []           # each: {"remaining": float, "tick_rate": float, "hp_per_tick": float}
        self.melee_shield_remaining: float = 0.0
        self.magic_shield_remaining: float = 0.0

        # Rally ATK buff
        self.rally_remaining: float = 0.0

        # Taunt: tracks when this heroine is taunting enemies (active on self)
        self.taunt_remaining: float = 0.0

        # Class ability cooldown
        ability_cfg = HEROINE_ABILITIES.get(role, None)
        self._ability_cfg = ability_cfg
        self._ability_cooldown: float = 0.0  # seconds remaining
        self.ability_cooldown_max: float = ability_cfg["cooldown"] if ability_cfg else 0.0

        # Attack timer
        self._attack_timer: float = random.uniform(0.0, 1.0 / max(self.atk_speed, 0.1))

    @property
    def ability_ready(self) -> bool:
        """Whether this heroine's class ability is off cooldown."""
        return self._ability_cfg is not None and self._ability_cooldown <= 0.0

    def use_ability(self) -> None:
        """Put the class ability on cooldown."""
        if self._ability_cfg:
            self._ability_cooldown = self._ability_cfg["cooldown"]

    def take_damage(self, raw_dmg: float, dmg_type: str) -> float:
        """Apply damage after armor/shield reductions. Returns actual damage dealt."""
        if not self.alive:
            return 0.0

        if dmg_type == "melee":
            reduction = self.armor
            if self.melee_shield_remaining > 0:
                reduction += raw_dmg * 0.25  # shield reduces by 25%
            actual = max(1.0, raw_dmg - reduction)
        else:  # magic
            reduction = 0.0
            if self.magic_shield_remaining > 0:
                reduction += raw_dmg * 0.25
            actual = max(1.0, raw_dmg - reduction)

        self.current_hp = max(0.0, self.current_hp - actual)
        if self.current_hp <= 0:
            self.alive = False
        return actual

    def heal(self, amount: float) -> float:
        """Heal by an absolute amount. Returns amount actually healed."""
        if not self.alive:
            return 0.0
        before = self.current_hp
        self.current_hp = min(self.max_hp, self.current_hp + amount)
        return self.current_hp - before

    @property
    def hp_pct(self) -> float:
        if self.max_hp <= 0:
            return 0.0
        return max(0.0, self.current_hp / self.max_hp)

    def level_up(self) -> None:
        """Increase all stats by LEVEL_UP_BONUS_PCT. Heals current HP proportionally."""
        hp_ratio = self.hp_pct
        self.max_hp *= (1.0 + LEVEL_UP_BONUS_PCT)
        self._base_atk *= (1.0 + LEVEL_UP_BONUS_PCT)
        if self.rally_remaining <= 0:
            self.atk = self._base_atk
        else:
            self.atk = self._base_atk * (1.0 + HEROINE_ABILITIES.get("Balanced", {}).get("atk_bonus_pct", 0.20))
        self.atk_speed *= (1.0 + LEVEL_UP_BONUS_PCT)
        self.armor *= (1.0 + LEVEL_UP_BONUS_PCT)
        self.current_hp = self.max_hp * min(1.0, hp_ratio)  # keep same HP%, cap at max

    def tick_buffs(self, dt: float) -> None:
        """Advance shield timers, HoTs, ability cooldown, taunt/rally durations."""
        if self.melee_shield_remaining > 0:
            self.melee_shield_remaining = max(0.0, self.melee_shield_remaining - dt)
        if self.magic_shield_remaining > 0:
            self.magic_shield_remaining = max(0.0, self.magic_shield_remaining - dt)
        if self._ability_cooldown > 0:
            self._ability_cooldown = max(0.0, self._ability_cooldown - dt)
        if self.taunt_remaining > 0:
            self.taunt_remaining = max(0.0, self.taunt_remaining - dt)
        if self.rally_remaining > 0:
            self.rally_remaining = max(0.0, self.rally_remaining - dt)
            if self.rally_remaining <= 0:
                self.atk = self._base_atk  # rally expired, reset ATK

        # Process HoTs
        for hot in list(self.active_hots):
            hot["remaining"] -= dt
            ticks = int((hot["remaining"] + dt) / hot["tick_rate"]) - int(hot["remaining"] / hot["tick_rate"])
            for _ in range(max(0, ticks)):
                self.heal(hot["hp_per_tick"])
            if hot["remaining"] <= 0:
                self.active_hots.remove(hot)


class EnemyUnit:
    """An enemy in the current wave."""

    def __init__(self, enemy_type: str, wave: int, is_elite: bool = False):
        base = ENEMY_TYPES.get(enemy_type, ENEMY_TYPES["skeleton"])
        self.enemy_type = enemy_type
        self.name = ENEMY_NAMES.get(enemy_type, enemy_type.title())
        self.dmg_type = base["dmg_type"]
        self.behavior = base["behavior"]
        self.is_elite = is_elite

        hp_mult = ENEMY_HP_SCALING ** (wave - 1)
        atk_mult = ENEMY_ATK_SCALING ** (wave - 1)
        if is_elite:
            hp_mult *= BOSS_HP_MULTIPLIER
            atk_mult *= BOSS_ATK_MULTIPLIER

        self.max_hp = float(base["base_hp"]) * hp_mult
        self.current_hp = self.max_hp
        self.atk = float(base["base_atk"]) * atk_mult
        self.atk_speed = float(base["atk_speed"])
        self.alive = True

        # Visual position (set by WaveManager)
        self.x: float = 0.0
        self.y: float = 0.0

        # Attack timer
        self._attack_timer: float = random.uniform(0.0, 1.0 / max(self.atk_speed, 0.1))

    def take_damage(self, raw_dmg: float) -> float:
        if not self.alive:
            return 0.0
        actual = max(1.0, raw_dmg)
        self.current_hp = max(0.0, self.current_hp - actual)
        if self.current_hp <= 0:
            self.alive = False
        return actual

    @property
    def hp_pct(self) -> float:
        if self.max_hp <= 0:
            return 0.0
        return max(0.0, self.current_hp / self.max_hp)


class Spell:
    """A heal/shield spell."""

    def __init__(self, spell_id: str):
        cfg = SPELLS[spell_id]
        self.spell_id = spell_id
        self.name = cfg["name"]
        self.hotkey = cfg["hotkey"]
        self.cooldown = float(cfg["cooldown"])
        self.current_cooldown: float = 0.0
        self.unlocked_at_wave = int(cfg["unlock_wave"])
        self.effect_type = cfg["effect_type"]
        self._cfg = cfg
        self.level: int = 0  # upgrade level (0 = base)

    @property
    def is_ready(self) -> bool:
        return self.current_cooldown <= 0.0

    def use(self) -> None:
        """Put spell on cooldown."""
        self.current_cooldown = self.cooldown

    def tick(self, dt: float) -> None:
        if self.current_cooldown > 0:
            self.current_cooldown = max(0.0, self.current_cooldown - dt)

    def _effective_min_pct(self, key: str) -> float:
        """Compute the effective minimum heal % for this spell at its current level."""
        base = self._cfg.get(key, 0)
        lvl = self.level
        if lvl == 0:
            return base
        # Levels 1-10: +1% to min only
        # Levels 11+: +1% to both min and max, so min gets +1% per level
        return base + lvl * SPELL_LEVEL_MIN_BONUS

    def _effective_max_pct(self, key: str) -> float:
        """Compute the effective maximum heal % for this spell at its current level."""
        base = self._cfg.get(key, 0)
        lvl = self.level
        if lvl == 0:
            return base
        # Levels 11+: +1% to max per level beyond 10
        extra = max(0, lvl - (SPELL_LEVEL_MAX_START - 1))
        return base + extra * SPELL_LEVEL_MIN_BONUS

    def get_heal_amount(self, target: HeroineUnit) -> float:
        """Get a random heal amount for the primary target (with level bonuses)."""
        min_pct = self._effective_min_pct("heal_min_pct")
        max_pct = self._effective_max_pct("heal_max_pct")
        pct = random.uniform(min_pct, max_pct)
        return target.max_hp * pct

    def get_adjacent_heal_amount(self, target: HeroineUnit) -> float:
        """Get a random heal amount for adjacent targets (Major Heal), with level bonuses."""
        min_pct = self._effective_min_pct("adjacent_heal_min_pct")
        max_pct = self._effective_max_pct("adjacent_heal_max_pct")
        pct = random.uniform(min_pct, max_pct)
        return target.max_hp * pct

    def get_hot_pct(self) -> float:
        """Get a random HOT percentage (for Healing Rain), with level bonuses."""
        min_pct = self._effective_min_pct("hot_min_pct")
        max_pct = self._effective_max_pct("hot_max_pct")
        return random.uniform(min_pct, max_pct)


class WaveManager:
    """Manages wave progression and enemy spawning."""

    def __init__(self):
        self.current_wave: int = 0
        self.enemies: list[EnemyUnit] = []
        self._boss_spawned: set[int] = set()

    def get_enemy_pool(self, wave: int) -> list[str]:
        """Get available enemy types for a given wave."""
        pool = []
        for wave_min, wave_max, types in ENEMY_POOLS:
            if wave >= wave_min:
                # Add new types from this range
                if wave <= wave_max + 2:  # keep adding from previous ranges too
                    pool.extend(types)
                elif wave <= wave_max:
                    pool.extend(types)
            else:
                break
        # Deduplicate while preserving order
        seen = set()
        result = []
        for t in pool:
            if t not in seen:
                seen.add(t)
                result.append(t)
        return result

    def spawn_wave(self, wave: int) -> list[EnemyUnit]:
        """Create enemies for a wave."""
        self.current_wave = wave
        self.enemies = []

        num_enemies = WAVE_BASE_ENEMIES + (wave - 1) * WAVE_ENEMIES_INCREMENT
        pool = self.get_enemy_pool(wave)

        if not pool:
            pool = ["skeleton"]

        for i in range(int(num_enemies)):
            etype = random.choice(pool)
            enemy = EnemyUnit(etype, wave)
            self.enemies.append(enemy)

        # Boss spawn
        if wave in BOSS_WAVES and wave not in self._boss_spawned:
            self._boss_spawned.add(wave)
            boss_type = "ogre" if wave <= 10 else ("lich" if wave <= 20 else "demon")
            if boss_type in pool or True:
                boss = EnemyUnit(boss_type, wave, is_elite=True)
                self.enemies.insert(0, boss)

        # Assign positions
        self._layout_enemies()
        return list(self.enemies)

    def _layout_enemies(self) -> None:
        """Assign screen positions to enemies in a grid on the right side."""
        n = len(self.enemies)
        if n == 0:
            return

        cols = max(1, min(5, int(math.ceil(math.sqrt(n * 1.5)))))
        rows = int(math.ceil(n / cols))

        for i, enemy in enumerate(self.enemies):
            col = i % cols
            row = i // cols

            # X: spread across the enemy area
            x_min, x_max = ENEMY_AREA_X_RANGE
            x_range = x_max - x_min
            x = x_min + (col + 0.5) * (x_range / cols)

            # Y: stacked from top to bottom within play area
            y = 0.85 - (row + 0.5) * (0.75 / max(rows, 1))

            enemy.x = x
            enemy.y = y


class HealHeroinesGame:
    """Core game state and logic."""

    def __init__(self, heroines: list[HeroineUnit], paid_mode: bool):
        self.heroines = heroines
        self.enemies: list[EnemyUnit] = []
        self.spells: list[Spell] = [Spell(sid) for sid in ["minor_heal", "major_heal", "healing_rain", "melee_shield", "magic_shield"]]
        self.wave_manager = WaveManager()
        self.current_wave: int = 0
        self.elapsed_time: float = 0.0
        self.paid_mode: bool = paid_mode
        self.game_over: bool = False

        # Stats tracking
        self.total_kills: int = 0
        self.total_healing: float = 0.0
        self.wave_reached: int = 0

        # Projectile list: each is {"from": (x,y), "to": (x,y), "progress": 0-1, "dmg_type": str, "damage": float, "target": obj}
        self.projectiles: list = []

        # Spell targeting
        self.targeting_spell: Spell | None = None

        # Level-up pending (set when wave completes, cleared after player picks)
        self._level_up_pending: bool = False
        self._level_up_count: int = 0  # how many times leveled up (display only)

        # Player-designated focus target (click an enemy to focus-fire)
        self.focus_enemy: EnemyUnit | None = None

        # Recently killed enemies (cleared each frame by screen after FX)
        self._recent_deaths: list[EnemyUnit] = []

        # Damage number events: {"amount": float, "pos": (x_norm, y_norm), "dmg_type": str}
        self._pending_damage_numbers: list[dict] = []

        # Spell upgrade points
        self._spell_points: int = 0
        self._spell_levels: dict[str, int] = {}  # spell_id -> level

    def get_spell_level(self, spell_id: str) -> int:
        """Return the current level of a spell."""
        return self._spell_levels.get(spell_id, 0)

    def get_upgrade_cost(self, level: int) -> int:
        """Cost to upgrade from level to level+1. Cost increases linearly."""
        return SPELL_UPGRADE_BASE_COST + level * SPELL_UPGRADE_COST_INCREMENT

    def can_upgrade(self, spell_id: str) -> bool:
        """Check if player has enough points to upgrade this spell."""
        lvl = self.get_spell_level(spell_id)
        return self._spell_points >= self.get_upgrade_cost(lvl)

    def upgrade_spell(self, spell_id: str) -> bool:
        """Spend points to increase a spell's level. Returns True if successful."""
        lvl = self.get_spell_level(spell_id)
        cost = self.get_upgrade_cost(lvl)
        if self._spell_points < cost:
            return False
        self._spell_points -= cost
        new_lvl = lvl + 1
        self._spell_levels[spell_id] = new_lvl
        # Update the Spell object's level
        for s in self.spells:
            if s.spell_id == spell_id:
                s.level = new_lvl
                return True
        return False

    def award_points_for_kill(self, enemy: EnemyUnit) -> None:
        """Award spell upgrade points when an enemy is killed."""
        base = ENEMY_POINT_VALUES.get(enemy.enemy_type, 1)
        if enemy.is_elite:
            base *= 2
        self._spell_points += base

    def start(self) -> None:
        """Begin game — spawn wave 1."""
        self._advance_wave()

    def _advance_wave(self) -> None:
        """Progress to the next wave."""
        self.current_wave += 1
        self.wave_reached = max(self.wave_reached, self.current_wave)
        self.enemies = self.wave_manager.spawn_wave(self.current_wave)

        # Reset attack timers on spawn
        for h in self.heroines:
            if h.alive:
                h._attack_timer = random.uniform(0.0, 0.5 / max(h.atk_speed, 0.1))

        # Stagger enemy initial attacks: when > 6 enemies spawn at once,
        # it's impossible to heal through all of them attacking simultaneously.
        # Spread their first attacks across a wider window.
        num_enemies = len(self.enemies)
        _STAGGER_DELAY = 0.35  # seconds between each additional enemy's attack
        if num_enemies > 6:
            for i, e in enumerate(self.enemies):
                if i < 6:
                    e._attack_timer = random.uniform(0.0, 0.5 / max(e.atk_speed, 0.1))
                else:
                    extra_delay = (i - 5) * _STAGGER_DELAY
                    e._attack_timer = 0.5 / max(e.atk_speed, 0.1) + extra_delay + random.uniform(0.0, 0.2)
        else:
            for e in self.enemies:
                e._attack_timer = random.uniform(0.0, 0.5 / max(e.atk_speed, 0.1))

    def update(self, dt: float) -> None:
        """Main game tick."""
        if self.game_over:
            return

        self.elapsed_time += dt

        # Tick spells
        for s in self.spells:
            s.tick(dt)

        # Tick heroine buffs
        for h in self.heroines:
            if h.alive:
                h.tick_buffs(dt)

        # Heroine attacks
        self._process_heroine_attacks(dt)

        # Enemy attacks
        self._process_enemy_attacks(dt)

        # Move projectiles
        self._update_projectiles(dt)

        # Check wave complete
        if self._check_wave_complete():
            if self.current_wave >= MAX_WAVE:
                self.game_over = True
            else:
                # Set pending flag for level-up; screen will show modal and call apply_level_up
                self._level_up_pending = True

        # Check game over (all heroines dead)
        if self._check_all_dead():
            self.game_over = True

    def _process_heroine_attacks(self, dt: float) -> None:
        """Heroines auto-attack enemies with distributed targeting to reduce overkill."""
        alive_enemies = [e for e in self.enemies if e.alive]
        if not alive_enemies:
            return

        # Calculate in-flight damage heading to each enemy
        incoming_dmg: dict = {id(e): 0.0 for e in alive_enemies}
        for proj in self.projectiles:
            if proj.get("target_is_enemy") and proj["target_obj"] and proj["target_obj"].alive:
                incoming_dmg[id(proj["target_obj"])] = incoming_dmg.get(id(proj["target_obj"]), 0) + proj["damage"]

        # If player designated a focus target and it's still alive, all heroines attack it
        if self.focus_enemy and self.focus_enemy.alive:
            focus_target = self.focus_enemy
        else:
            self.focus_enemy = None
            # Sort enemies: prioritize those NOT about to die from in-flight damage
            def _target_score(e):
                overkill = incoming_dmg.get(id(e), 0) - e.current_hp
                return (0 if overkill >= 0 else -1, e.hp_pct)
            sorted_enemies = sorted(alive_enemies, key=_target_score)
            focus_target = None

        for i, h in enumerate(self.heroines):
            if not h.alive:
                continue
            h._attack_timer -= dt
            if h._attack_timer <= 0:
                h._attack_timer = 1.0 / max(h.atk_speed, 0.1)
                # Pick target: focus target if set, otherwise round-robin
                if focus_target and focus_target.alive:
                    target = focus_target
                else:
                    idx = i % len(sorted_enemies)
                    target = sorted_enemies[idx]
                self._spawn_projectile(
                    from_pos=(HEROINE_X_POSITION, HEROINE_Y_POSITIONS[h.position_index]),
                    to_pos=(target.x, target.y),
                    dmg_type=h.dmg_type,
                    damage=h.atk,
                    target_is_enemy=True,
                    target_obj=target,
                )

    def _process_enemy_attacks(self, dt: float) -> None:
        """Enemies attack heroines with varied bullet patterns (burst, arc, size)."""
        alive_heroines = [h for h in self.heroines if h.alive]
        if not alive_heroines:
            return

        for e in self.enemies:
            if not e.alive:
                continue
            e._attack_timer -= dt
            if e._attack_timer <= 0:
                e._attack_timer = 1.0 / max(e.atk_speed, 0.1)

                base = ENEMY_TYPES.get(e.enemy_type, ENEMY_TYPES["skeleton"])
                burst = base.get("burst_count", 1)
                delay = base.get("burst_delay", 0.0)
                bscale = base.get("bullet_scale", 1.0)
                arc = base.get("arc_height", 0.0)
                sprofile = base.get("speed_profile", "constant")

                # Pick target once per attack
                target = self._pick_enemy_target(e, alive_heroines)
                if not target:
                    continue

                # Fire burst: split total ATK across burst count, fire with staggered delays
                dmg_per_bullet = e.atk / burst
                for bi in range(burst):
                    def _fire(burst_idx=bi):
                        if not e.alive or not target.alive:
                            return
                        self._spawn_projectile(
                            from_pos=(e.x, e.y),
                            to_pos=(HEROINE_X_POSITION, HEROINE_Y_POSITIONS[target.position_index]),
                            dmg_type=e.dmg_type,
                            damage=dmg_per_bullet,
                            target_is_enemy=False,
                            target_obj=target,
                            source_obj=e,
                            bullet_scale=bscale,
                            arc_height=arc + (burst_idx * 0.02) if burst > 1 else arc,
                            speed_profile=sprofile,
                        )
                    if bi == 0:
                        _fire(0)
                    else:
                        Clock.schedule_once(lambda dt, b=bi: _fire(b), delay * bi)

    def _pick_enemy_target(self, enemy: EnemyUnit, alive_heroines: list[HeroineUnit]) -> HeroineUnit | None:
        if not alive_heroines:
            return None

        # Taunt overrides all behaviors: any taunting heroine forces all enemies to target her
        taunting = [h for h in alive_heroines if h.taunt_remaining > 0]
        if taunting:
            # If multiple taunting, pick the first one (most recent or highest position)
            return taunting[0]

        if enemy.behavior == "weakest":
            return min(alive_heroines, key=lambda h: h.hp_pct)
        elif enemy.behavior == "focus":
            # Always target the same heroine (position 0 or first alive)
            return alive_heroines[0]
        else:  # random
            return random.choice(alive_heroines)

    def _spawn_projectile(self, from_pos: tuple, to_pos: tuple, dmg_type: str,
                          damage: float, target_is_enemy: bool, target_obj,
                          bullet_scale: float = 1.0, arc_height: float = 0.0,
                          speed_profile: str = "constant", source_obj=None) -> None:
        """Spawn a projectile with size, arc, speed profile, and optional switch target."""
        proj = {
            "from": from_pos,
            "to": to_pos,
            "progress": 0.0,
            "_linear": 0.0,
            "dmg_type": dmg_type,
            "damage": damage,
            "target_is_enemy": target_is_enemy,
            "target_obj": target_obj,
            "source_obj": source_obj,
            "bullet_scale": bullet_scale,
            "arc_height": arc_height,
            "speed_profile": speed_profile,
        }

        # Switching projectiles: pick a different alive heroine as the visual decoy
        if speed_profile == "switching" and not target_is_enemy:
            other_heroines = [h for h in self.heroines if h.alive and h is not target_obj]
            if other_heroines:
                decoy = random.choice(other_heroines)
                proj["_switch_target"] = decoy
                proj["_switch_point"] = SWITCH_SWAP_POINT
                proj["bullet_scale"] = max(bullet_scale, 1.3)  # ensure visible

        self.projectiles.append(proj)

    def _update_projectiles(self, dt: float) -> None:
        """Move projectiles toward targets with speed profiles and arc, apply damage on arrival.

        Projectiles from dead enemies are automatically cleaned up."""
        dx_px = Window.width * (ENEMY_AREA_X_RANGE[1] - HEROINE_X_POSITION)
        speed = PROJECTILE_SPEED / max(dx_px, 1)  # Normalize speed to screen coords

        for proj in list(self.projectiles):
            # Clean up bullets from dead enemies
            source = proj.get("source_obj")
            if source is not None and not source.alive:
                self.projectiles.remove(proj)
                continue

            proj["_linear"] += speed * dt
            linear = min(1.0, proj["_linear"])
            proj["progress"] = _ease_progress(proj.get("speed_profile", "constant"), linear)

            if linear >= 1.0:
                if proj["target_obj"] and getattr(proj["target_obj"], "alive", False):
                    if proj["target_is_enemy"]:
                        dmg_dealt = proj["target_obj"].take_damage(proj["damage"])
                        self._pending_damage_numbers.append({
                            "amount": dmg_dealt,
                            "pos": (proj["target_obj"].x, proj["target_obj"].y),
                            "dmg_type": proj["dmg_type"],
                        })
                        if not proj["target_obj"].alive:
                            self.total_kills += 1
                            self.award_points_for_kill(proj["target_obj"])
                            self._recent_deaths.append(proj["target_obj"])
                    else:
                        proj["target_obj"].take_damage(proj["damage"], proj["dmg_type"])
                self.projectiles.remove(proj)

    def _check_wave_complete(self) -> bool:
        """All enemies defeated?"""
        return all(not e.alive for e in self.enemies)

    def _check_all_dead(self) -> bool:
        return all(not h.alive for h in self.heroines)

    def cast_spell(self, spell: Spell, target: HeroineUnit) -> str:
        """Cast a spell on a heroine. Returns feedback string."""
        if not spell.is_ready:
            return "On cooldown"
        if not target.alive:
            return "Target is dead"

        cfg = SPELLS[spell.spell_id]
        spell.use()

        if spell.effect_type == "heal":
            amount = spell.get_heal_amount(target)
            healed = target.heal(amount)
            self.total_healing += healed

            # Major Heal also heals adjacent
            if spell.spell_id == "major_heal":
                idx = target.position_index
                for offset in [-1, 1]:
                    adj_idx = idx + offset
                    if 0 <= adj_idx < len(self.heroines):
                        adj = self.heroines[adj_idx]
                        if adj.alive:
                            adj_amount = spell.get_adjacent_heal_amount(adj)
                            adj_healed = adj.heal(adj_amount)
                            self.total_healing += adj_healed

        elif spell.effect_type == "hot":
            hot_pct = spell.get_hot_pct()
            hot_duration = cfg["hot_duration"]
            total_hp = target.max_hp * hot_pct
            tick_rate = 0.25  # 4 ticks/sec
            hp_per_tick = total_hp / (hot_duration / tick_rate)
            target.active_hots.append({
                "remaining": hot_duration,
                "tick_rate": tick_rate,
                "hp_per_tick": hp_per_tick,
            })
            self.total_healing += total_hp

        elif spell.effect_type == "shield_melee":
            target.melee_shield_remaining = cfg["shield_duration"]

        elif spell.effect_type == "shield_magic":
            target.magic_shield_remaining = cfg["shield_duration"]

        return ""

    def cast_ability(self, heroine: HeroineUnit) -> str:
        """Activate a heroine's class ability. Returns empty string on success, error message on failure."""
        if not heroine.alive:
            return "Heroine is dead"
        if not heroine.ability_ready:
            return "On cooldown"

        role = heroine.role
        ability = HEROINE_ABILITIES.get(role)
        if not ability:
            return "No ability"

        heroine.use_ability()

        if role == "Tank":
            # Taunt: forces all enemies to target this heroine
            heroine.taunt_remaining = ability["duration"]
            return f"{heroine.name}: Taunt! ({ability['duration']}s)"

        elif role == "Assassin":
            # Backstab: 200% ATK to weakest enemy
            alive_enemies = [e for e in self.enemies if e.alive]
            if not alive_enemies:
                return "No enemies"
            target = min(alive_enemies, key=lambda e: e.hp_pct)
            dmg = heroine.atk * ability["dmg_pct"]
            dmg_dealt = target.take_damage(dmg)
            self._pending_damage_numbers.append({
                "amount": dmg_dealt,
                "pos": (target.x, target.y),
                "dmg_type": "backstab",
            })
            if not target.alive:
                self.total_kills += 1
                self.award_points_for_kill(target)
                self._recent_deaths.append(target)
            return f"{heroine.name}: Backstab! {dmg:.0f} dmg to {target.name}"

        elif role == "Caster":
            # Mana Surge: 15-25% HP to all alive heroines
            pct = random.uniform(ability["heal_min_pct"], ability["heal_max_pct"])
            total_healed = 0.0
            for h in self.heroines:
                if h.alive:
                    amount = h.max_hp * pct
                    h.heal(amount)
                    total_healed += amount
            self.total_healing += total_healed
            return f"{heroine.name}: Mana Surge! +{pct:.0%} HP to all"

        elif role == "Archer":
            # Volley: 3 quick projectiles at random enemies
            alive_enemies = [e for e in self.enemies if e.alive]
            if not alive_enemies:
                return "No enemies"
            count = ability["volley_count"]
            for _ in range(count):
                target = random.choice(alive_enemies)
                if not target.alive:
                    continue
                self._spawn_projectile(
                    from_pos=(HEROINE_X_POSITION, HEROINE_Y_POSITIONS[heroine.position_index]),
                    to_pos=(target.x, target.y),
                    dmg_type=heroine.dmg_type,
                    damage=heroine.atk * ability["dmg_pct"],
                    target_is_enemy=True,
                    target_obj=target,
                    speed_profile="jet",
                )
            return f"{heroine.name}: Volley! {count} arrows"

        elif role == "Balanced":
            # Rally: +20% ATK to all heroines for 5s
            bonus_pct = ability["atk_bonus_pct"]
            for h in self.heroines:
                if h.alive:
                    if h.rally_remaining <= 0:
                        # Only apply bonus if not already rallied
                        h.atk = h._base_atk * (1.0 + bonus_pct)
                    h.rally_remaining = ability["duration"]
            return f"{heroine.name}: Rally! +{bonus_pct:.0%} ATK ({ability['duration']}s)"

        return ""

    def apply_level_up(self, heroine: HeroineUnit) -> None:
        """Apply level-up to chosen heroine and advance to next wave."""
        heroine.level_up()
        self._level_up_count += 1
        self._level_up_pending = False
        self._advance_wave()


class HealHeroinesScreen(Screen):
    """Main Heal the Heroines game screen."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._cfg = HEAL_HEROINES_LAYOUT

        # State
        self._paid_mode = False
        self._game: HealHeroinesGame | None = None
        self._selected_heroines: list[int] = []   # card numbers
        self._game_active = False
        self._paused = False
        self._clocks: list = []
        self._targeting_spell: Spell | None = None

        # Canvas cache
        self._draw_objects: dict = {}
        self._enemy_textures: dict = {}  # enemy_type -> CoreImage texture
        self._heroine_textures: dict = {}  # card_number -> CoreImage texture
        self._ability_textures: dict = {}  # role -> CoreImage texture for ability icons

        self._build_ui()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        cfg = self._cfg
        root = FloatLayout()

        # Background image (behind everything)
        bg_path = game_assets.heal_art_path("HTH_BG_Wave1.png")
        if os.path.exists(bg_path):
            with root.canvas.before:
                self._bg_tex = CoreImage(bg_path).texture
                self._bg_img_rect = Rectangle(texture=self._bg_tex, pos=root.pos, size=root.size)
            root.bind(
                pos=lambda i, v: setattr(self._bg_img_rect, "pos", i.pos),
                size=lambda i, v: setattr(self._bg_img_rect, "size", i.size),
            )

        # Dark overlay background
        with root.canvas.before:
            Color(*cfg["background_color"])
            self._bg_rect = Rectangle(pos=root.pos, size=root.size)
        root.bind(
            pos=lambda i, v: setattr(self._bg_rect, "pos", i.pos),
            size=lambda i, v: setattr(self._bg_rect, "size", i.size),
        )

        # ── HUD bar ──
        hud_cfg = cfg["hud"]
        hud = BoxLayout(
            orientation="horizontal",
            pos_hint=hud_cfg["pos_hint"],
            size_hint=hud_cfg["size_hint"],
            spacing=hud_cfg["spacing"],
            padding=hud_cfg["padding"],
        )
        with hud.canvas.before:
            Color(*hud_cfg["bg_color"])
            hud._bg_rect = Rectangle(pos=hud.pos, size=hud.size)
            hud.bind(pos=lambda i, v: setattr(i._bg_rect, "pos", i.pos),
                     size=lambda i, v: setattr(i._bg_rect, "size", i.size))

        lbl_cfg = cfg["hud_label"]
        self._wave_label = Label(
            text="Wave: 0",
            font_name=game_assets.font_path(lbl_cfg["font_name_key"]),
            font_size=lbl_cfg["font_size"], color=lbl_cfg["color"],
            size_hint=(0.33, 1), halign="left", valign="middle",
        )
        self._wave_label.bind(size=self._wave_label.setter("text_size"))
        hud.add_widget(self._wave_label)

        self._enemies_label = Label(
            text="Enemies: 0",
            font_name=game_assets.font_path(lbl_cfg["font_name_key"]),
            font_size=lbl_cfg["font_size"], color=lbl_cfg["color"],
            size_hint=(0.34, 1), halign="center", valign="middle",
        )
        self._enemies_label.bind(size=self._enemies_label.setter("text_size"))
        hud.add_widget(self._enemies_label)

        self._timer_label = Label(
            text="0:00",
            font_name=game_assets.font_path(lbl_cfg["font_name_key"]),
            font_size=lbl_cfg["font_size"], color=lbl_cfg["color"],
            size_hint=(0.33, 1), halign="right", valign="middle",
        )
        self._timer_label.bind(size=self._timer_label.setter("text_size"))
        hud.add_widget(self._timer_label)

        # Spell points label (replaces timer in right third when points exist)
        self._points_label = Label(
            text="",
            font_name=game_assets.font_path(lbl_cfg["font_name_key"]),
            font_size=lbl_cfg["font_size"], color=(0.35, 0.85, 0.85, 1.0),
            size_hint=(0.33, 1), halign="right", valign="middle",
        )
        self._points_label.bind(size=self._points_label.setter("text_size"))
        hud.add_widget(self._points_label)

        root.add_widget(hud)

        # ── Play area ──
        play_cfg = cfg["play_area"]
        self._play_area = FloatLayout(
            pos_hint=play_cfg["pos_hint"],
            size_hint=play_cfg["size_hint"],
        )
        root.add_widget(self._play_area)

        # ── Spell bar ──
        self._spell_buttons = []
        bar_cfg = cfg["spell_bar"]
        spell_bar = BoxLayout(
            orientation="horizontal",
            pos_hint=bar_cfg["pos_hint"], size_hint=bar_cfg["size_hint"],
            spacing=bar_cfg["spacing"], padding=bar_cfg["padding"],
        )
        with spell_bar.canvas.before:
            Color(*bar_cfg["bg_color"])
            spell_bar._bg_rect = Rectangle(pos=spell_bar.pos, size=spell_bar.size)
            spell_bar.bind(pos=lambda i, v: setattr(i._bg_rect, "pos", i.pos),
                           size=lambda i, v: setattr(i._bg_rect, "size", i.size))

        for sid in ["minor_heal", "major_heal", "healing_rain", "melee_shield", "magic_shield"]:
            scfg = SPELLS[sid]
            btn_cfg = cfg["spell_button"]
            img_path = get_spell_image_path(sid)

            # Composite: FloatLayout with Image + Label overlay
            container = FloatLayout(size_hint=(btn_cfg["width_pct"], 1))

            # Persistent background: Color + Rectangle (color updated per-frame by _update_spell_buttons)
            with container.canvas.before:
                container._bg_color = Color(*btn_cfg["available_color"])
                container._bg_rect = Rectangle(pos=container.pos, size=container.size)
            container.bind(
                pos=lambda i, v, r=container._bg_rect: setattr(r, "pos", i.pos),
                size=lambda i, v, r=container._bg_rect: setattr(r, "size", i.size),
            )

            # Spell image
            if img_path and os.path.exists(img_path):
                img = Image(
                    source=img_path,
                    size_hint=(0.90, 0.78),
                    pos_hint={"center_x": 0.5, "top": 0.92},
                    allow_stretch=True, keep_ratio=True,
                )
                container.add_widget(img)
                container._spell_image = img

            # Hotkey label (top-left)
            hotkey_label = Label(
                text=scfg["hotkey"],
                font_name=game_assets.font_path(btn_cfg["font_name"]),
                font_size=btn_cfg.get("hotkey_font_size", "18sp"),
                color=(1, 1, 1, 0.9),
                size_hint=(0.25, 0.25),
                pos_hint={"x": 0.02, "top": 1.0},
                halign="left", valign="top",
                bold=True,
            )
            hotkey_label.bind(size=hotkey_label.setter("text_size"))
            container.add_widget(hotkey_label)
            container._hotkey_label = hotkey_label

            # Cooldown / status label (bottom-center)
            cd_label = Label(
                text="",
                font_name=game_assets.font_path(btn_cfg["font_name"]),
                font_size=btn_cfg.get("cd_font_size", "16sp"),
                color=(1, 1, 1, 1),
                size_hint=(1, 0.22),
                pos_hint={"x": 0, "y": 0},
                halign="center", valign="middle",
            )
            cd_label.bind(size=cd_label.setter("text_size"))
            container.add_widget(cd_label)
            container._cd_label = cd_label

            container.bind(on_touch_down=lambda _, touch, s=sid: self._on_spell_click_container(s, touch))
            self._spell_buttons.append(container)

            # "+" upgrade button (hidden by default, shown when upgrade available)
            upgrade_btn = Button(
                text="+",
                font_size="12sp",
                size_hint=(None, None),
                size=(44, 24),
                pos_hint={"right": 1.0, "top": 1.0},
                background_normal="",
                background_color=(0.25, 0.55, 0.25, 0.90),
                color=(1, 1, 1, 1),
                bold=True,
                opacity=0,
                disabled=True,
            )
            upgrade_btn.bind(on_release=lambda _, s=sid: self._on_upgrade_spell(s))
            container.add_widget(upgrade_btn)
            container._upgrade_btn = upgrade_btn

            # Progress bar: shows points toward next upgrade (thin bar at bottom)
            bar_h = 4
            container._upgrade_progress = 0.0  # fraction 0-1, updated each frame
            with container.canvas.after:
                # Background bar (dark)
                container._prog_bg_color = Color(0.08, 0.07, 0.10, 0.7)
                container._prog_bg_rect = Rectangle(pos=(0, 0), size=(1, bar_h))
                # Fill bar
                container._prog_fill_color = Color(0.25, 0.40, 0.70, 0.75)
                container._prog_fill_rect = Rectangle(pos=(0, 0), size=(0, bar_h))
            container.bind(
                pos=lambda i, v, br=container._prog_bg_rect, fr=container._prog_fill_rect, h=bar_h: (
                    setattr(br, "pos", (i.pos[0], i.pos[1])),
                    setattr(fr, "pos", (i.pos[0], i.pos[1]))
                ),
                size=lambda i, v, br=container._prog_bg_rect, fr=container._prog_fill_rect: (
                    setattr(br, "size", (i.size[0], 4)),
                ),
            )

            spell_bar.add_widget(container)

        root.add_widget(spell_bar)
        self._spell_bar = spell_bar

        # Key binding
        self._key_map = {ord("q"): 0, ord("w"): 1, ord("e"): 2, ord("r"): 3, ord("t"): 4}

        self.add_widget(root)
        self._root = root

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_pre_enter(self, *args):
        self._paid_mode = getattr(self, "paid_mode", False)
        self._game_active = False
        self._paused = False
        self._game = None
        self._selected_heroines = []
        self._targeting_spell = None
        self._enemy_textures.clear()
        self._heroine_textures.clear()
        self._ability_textures.clear()
        self._ability_textures.clear()

        # Track click-to-skip for tutorial
        self._tutorial_clickable = False

    def on_enter(self, *args):
        self._show_arrival_modal()

    def on_leave(self, *args):
        self._cleanup()

    def on_touch_down(self, touch):
        """Handle play area clicks for spell targeting, ability activation, and tutorial skip."""
        # Right-click cancels targeting
        if touch.button == 'right':
            if self._targeting_spell:
                self._targeting_spell = None
                self._update_spell_buttons()
                return True
            return super().on_touch_down(touch)

        # Tutorial click-to-skip
        if self._tutorial_clickable and not self._game_active:
            self._skip_tutorial()
            return True

        if not self._game_active or not self._game:
            return super().on_touch_down(touch)

        # Check if we're in targeting mode
        if self._targeting_spell and self._game:
            # Check if click is on a living heroine
            hit = self._hit_test_heroine(touch.pos)
            if hit:
                self._game.cast_spell(self._targeting_spell, hit)
                self._spawn_spell_fx(self._targeting_spell, hit)
                self._targeting_spell = None
                self._update_spell_buttons()
                return True
            else:
                # Clicked outside heroines - cancel targeting
                self._targeting_spell = None
                self._update_spell_buttons()
                return True

        # Not in targeting mode: check if clicking a heroine for ability
        if self._game:
            hit = self._hit_test_heroine(touch.pos)
            if hit and hit.ability_ready:
                result = self._game.cast_ability(hit)
                if result:
                    self._spawn_ability_fx(hit)
                return True

        # Check if clicking an enemy to focus-fire
        if self._game:
            enemy = self._hit_test_enemy(touch.pos)
            if enemy and enemy.alive:
                self._game.focus_enemy = enemy
                return True

        return super().on_touch_down(touch)

    def _on_key_down(self, window, key, *args):
        """Handle keyboard input for spell hotkeys and pause."""
        if key == 27:  # Escape
            # If level-up modal is open, dismiss it and resume
            if hasattr(self, '_level_up_popup') and self._level_up_popup:
                self._level_up_popup.dismiss()
                self._level_up_popup = None
                self._paused = False
                if self._game:
                    self._game._level_up_pending = False
                    self._game._advance_wave()  # advance without level-up
                return True
            if self._targeting_spell:
                self._targeting_spell = None
                self._update_spell_buttons()
                return True
            if self._paused:
                self._resume_game()
                return True
            if self._game_active and self._game:
                self._show_pause_menu()
                return True
            return False

        if not self._game_active or not self._game or self._paused:
            return False
        if key in self._key_map:
            idx = self._key_map[key]
            if idx < len(self._game.spells):
                spell = self._game.spells[idx]
                self._activate_spell(spell)
            return True
        return False

    def _cleanup(self):
        """Cancel all clocks and clean up."""
        self._game_active = False
        self._paused = False
        self._tutorial_clickable = False

        # Immediately clear all active particle bursts
        ClickEffectManager.force_cleanup_all()

        # Clear game projectiles
        if self._game:
            self._game.projectiles.clear()

        if hasattr(self, '_tutorial_timer') and self._tutorial_timer:
            try:
                self._tutorial_timer.cancel()
            except Exception:
                pass
        Window.unbind(on_key_down=self._on_key_down)
        Window.unbind(mouse_pos=self._on_mouse_move)
        for clock in self._clocks:
            try:
                clock.cancel()
            except Exception:
                pass
        self._clocks.clear()
        self._play_area.clear_widgets()
        self._play_area.canvas.after.clear()
        if hasattr(self, "_results_popup") and self._results_popup:
            try:
                self._results_popup.dismiss()
            except Exception:
                pass
            self._results_popup = None
        if hasattr(self, "_pause_popup") and self._pause_popup:
            try:
                self._pause_popup.dismiss()
            except Exception:
                pass
            self._pause_popup = None
        if hasattr(self, "_level_up_popup") and self._level_up_popup:
            try:
                self._level_up_popup.dismiss()
            except Exception:
                pass
            self._level_up_popup = None
        self._enemy_textures.clear()
        self._heroine_textures.clear()
        self._ability_textures.clear()
        self._ability_textures.clear()

    # ------------------------------------------------------------------
    # Arrival Modal
    # ------------------------------------------------------------------

    def _show_arrival_modal(self):
        cfg = self._cfg["arrival_modal"]
        content = BoxLayout(orientation="vertical", padding=cfg["padding"], spacing=cfg["spacing"])

        if self._paid_mode:
            title_text = "Heal the Heroines!"
            body_text = f"Pay {PAID_ENTRY_COST} currency to earn milestone rewards.\nKeep your heroines alive as long as possible!"
            btn_text = f"Pay {PAID_ENTRY_COST} & Play!"
        else:
            title_text = "Heal the Heroines!"
            body_text = "Play for free? You won't earn any prizes, but it's great practice!"
            btn_text = "Let's Go!"

        content.add_widget(Label(
            text=title_text,
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size=cfg["title_font_size"], color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=36, halign="center", valign="middle",
        ))
        content.add_widget(Label(
            text=body_text,
            font_size=cfg["body_font_size"], color=(0.82, 0.78, 0.72, 1),
            size_hint=(1, None), height=50, halign="center", valign="middle",
        ))

        btn_row = BoxLayout(orientation="horizontal", size_hint=(1, None),
                            height=cfg["button_height"], spacing=8)
        confirm_btn = Button(text=btn_text, font_size=cfg["button_font_size"],
                             background_normal="", background_color=(0.28, 0.52, 0.28, 0.90),
                             color=(1, 1, 1, 1))
        back_btn = Button(text="Back to Store", font_size=cfg["button_font_size"],
                          background_normal="", background_color=(0.35, 0.30, 0.38, 0.90),
                          color=(0.85, 0.80, 0.90, 1))

        popup = Popup(title="", content=content, size_hint=cfg["size_hint"],
                      background_color=cfg["bg_color"], auto_dismiss=False)

        confirm_btn.bind(on_release=lambda _: self._on_arrival_confirm(popup))
        back_btn.bind(on_release=lambda _: self._on_arrival_back(popup))
        btn_row.add_widget(confirm_btn)
        btn_row.add_widget(back_btn)
        content.add_widget(btn_row)
        popup.open()

    def _on_arrival_confirm(self, popup):
        popup.dismiss()
        if self._paid_mode:
            if not can_afford_paid_entry():
                self._show_message(
                    "Not Enough Currency",
                    f"You need {PAID_ENTRY_COST} currency. Switching to free play.",
                    on_dismiss=lambda: setattr(self, "paid_mode", False),
                )
                self._paid_mode = False
            else:
                deduct_paid_entry()
        self._show_heroine_selection()

    def _on_arrival_back(self, popup):
        popup.dismiss()
        if self.manager:
            self.manager.current = "store"

    # ------------------------------------------------------------------
    # Heroine Selection Modal
    # ------------------------------------------------------------------

    def _show_heroine_selection(self):
        """Show modal to pick 4 heroines."""
        cfg = self._cfg["selection_modal"]
        self._selected_heroines = []

        content = BoxLayout(orientation="vertical", padding=cfg["padding"], spacing=8)

        # Title
        title = Label(
            text="Choose 4 Heroines",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size=cfg["title_font_size"], color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=40, halign="center", valign="middle",
        )
        content.add_widget(title)

        self._selection_counter = Label(
            text="Selected: 0/4",
            font_size=cfg["subtitle_font_size"], color=(0.82, 0.78, 0.72, 1),
            size_hint=(1, None), height=28, halign="center", valign="middle",
        )
        content.add_widget(self._selection_counter)

        # Scrollable grid of heroines
        grid = GridLayout(cols=cfg["cols"], spacing=cfg["spacing"],
                          size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))

        # Build heroine cells
        self._selection_cells = {}
        for cn in range(1, 36):
            stats = HEROINE_STATS.get(cn, ("Balanced", 10, 1.2, 120, 8, "melee"))
            name = self._heroine_name(cn)
            cell = self._build_heroine_selector_cell(cn, name, stats, cfg)
            grid.add_widget(cell)

        scroll = ScrollView(size_hint=(1, 1))
        scroll.add_widget(grid)
        content.add_widget(scroll)

        # Play button
        btn_row = BoxLayout(orientation="horizontal", size_hint=(1, None),
                            height=cfg["button_height"], spacing=8)
        self._play_btn = Button(
            text="Play", font_size=cfg["button_font_size"],
            background_normal="", background_color=(0.25, 0.25, 0.25, 0.50),
            color=(1, 1, 1, 1), disabled=True,
        )
        self._play_btn.bind(on_release=self._on_selection_confirm)
        back_sel_btn = Button(
            text="Back", font_size=cfg["button_font_size"],
            background_normal="", background_color=(0.35, 0.30, 0.38, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )
        back_sel_btn.bind(on_release=lambda _: self._go_to_store())
        btn_row.add_widget(self._play_btn)
        btn_row.add_widget(back_sel_btn)
        content.add_widget(btn_row)

        self._selection_popup = Popup(
            title="", content=content,
            size_hint=cfg["size_hint"], background_color=cfg["bg_color"],
            auto_dismiss=False,
        )
        self._selection_popup.open()

    def _build_heroine_selector_cell(self, cn, name, stats, cfg):
        role, atk, atk_speed, hp, armor, dmg_type = stats
        cell = BoxLayout(orientation="vertical", size_hint_y=None,
                         height=cfg["cell_height"], spacing=2, padding=[4, 2])

        # Icon: prefer idle image from heal_art, fall back to card_art/icons
        idle_path = get_heroine_idle_path(cn)
        if idle_path:
            icon_path = idle_path
        else:
            icon_path = game_assets.card_art_path(f"icons/{name.split(',')[0]}_Icon.png")
            if not os.path.exists(icon_path):
                icon_path = ""
        img = Image(source=icon_path, size_hint=(1, 0.55),
                     allow_stretch=True, keep_ratio=True)
        cell.add_widget(img)

        # Name
        cell.add_widget(Label(
            text=name.split(",")[0],
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="11sp", color=(1, 1, 1, 0.85),
            size_hint=(1, None), height=16, halign="center", valign="middle",
            shorten=True, shorten_from="right",
        ))

        # Role
        cell.add_widget(Label(
            text=f"{role} | ATK:{atk} HP:{hp}",
            font_size="9sp", color=(0.65, 0.60, 0.72, 1),
            size_hint=(1, None), height=14, halign="center", valign="middle",
        ))

        # Selection state
        btn = Button(
            text="Select",
            font_size="11sp", size_hint=(1, None), height=24,
            background_normal="", background_color=(0.30, 0.28, 0.40, 0.90),
            color=(1, 1, 1, 1),
        )
        btn.bind(on_release=lambda _, c=cn: self._toggle_heroine_selection(c))
        self._selection_cells[cn] = btn
        cell.add_widget(btn)

        return cell

    def _heroine_name(self, card_number):
        return HEROINE_NAMES.get(card_number, f"Heroine {card_number}")

    def _toggle_heroine_selection(self, cn):
        if cn in self._selected_heroines:
            self._selected_heroines.remove(cn)
        elif len(self._selected_heroines) < 4:
            self._selected_heroines.append(cn)
        else:
            return

        # Update buttons
        for c, btn in self._selection_cells.items():
            if c in self._selected_heroines:
                btn.text = "Selected"
                btn.background_color = (0.45, 0.35, 0.60, 0.90)
            else:
                btn.text = "Select"
                btn.background_color = (0.30, 0.28, 0.40, 0.90)

        self._selection_counter.text = f"Selected: {len(self._selected_heroines)}/4"
        if len(self._selected_heroines) == 4:
            self._play_btn.disabled = False
            self._play_btn.background_color = (0.28, 0.52, 0.28, 0.90)
        else:
            self._play_btn.disabled = True
            self._play_btn.background_color = (0.25, 0.25, 0.25, 0.50)

    def _on_selection_confirm(self, *args):
        if len(self._selected_heroines) != 4:
            return
        if self._selection_popup:
            self._selection_popup.dismiss()
        self._start_tutorial()

    # ------------------------------------------------------------------
    # Tutorial Overlay
    # ------------------------------------------------------------------

    def _start_tutorial(self):
        cfg = self._cfg["tutorial_overlay"]
        overlay = FloatLayout(size_hint=(1, 1), pos_hint={"x": 0, "y": 0})
        with overlay.canvas.before:
            Color(*cfg["bg_color"])
            overlay._bg_rect = Rectangle(pos=overlay.pos, size=overlay.size)
            overlay.bind(pos=lambda i, v: setattr(i._bg_rect, "pos", i.pos),
                         size=lambda i, v: setattr(i._bg_rect, "size", i.size))

        inner = BoxLayout(orientation="vertical", spacing=16,
                          size_hint=(0.82, 0.68),
                          pos_hint={"center_x": 0.5, "center_y": 0.5})

        tut_title = Label(
            text="Heal the Heroines!",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size=cfg["title_font_size"], color=cfg["title_color"],
            size_hint=(1, None), height=44, halign="center", valign="middle",
        )
        tut_title.bind(size=tut_title.setter("text_size"))
        inner.add_widget(tut_title)
        tut_l1 = Label(
            text="Q/W = Heals  |  E = Heal-over-Time\nR/T = Shields  |  Click heroine to cast",
            font_size=cfg["subtitle_font_size"], color=cfg["subtitle_color"],
            size_hint=(1, None), height=70, halign="center", valign="middle",
        )
        tut_l1.bind(size=tut_l1.setter("text_size"))
        inner.add_widget(tut_l1)
        tut_l2 = Label(
            text="Click a heroine to activate her class ability!\n(glowing icon on left when ready)",
            font_size=cfg["subtitle_font_size"], color=cfg["subtitle_color"],
            size_hint=(1, None), height=70, halign="center", valign="middle",
        )
        tut_l2.bind(size=tut_l2.setter("text_size"))
        inner.add_widget(tut_l2)
        tut_l3 = Label(
            text="Defeating enemies earns spell points \u2014\nuse the + button to upgrade spells!",
            font_size=cfg["subtitle_font_size"], color=cfg["subtitle_color"],
            size_hint=(1, None), height=70, halign="center", valign="middle",
        )
        tut_l3.bind(size=tut_l3.setter("text_size"))
        inner.add_widget(tut_l3)
        tut_l4 = Label(
            text="Click an enemy to focus-fire \u2014\nall heroines will target it together!",
            font_size=cfg["subtitle_font_size"], color=cfg["subtitle_color"],
            size_hint=(1, None), height=70, halign="center", valign="middle",
        )
        tut_l4.bind(size=tut_l4.setter("text_size"))
        inner.add_widget(tut_l4)

        self._tutorial_countdown = TUTORIAL_OVERLAY_SECONDS
        self._tutorial_label = Label(
            text="4",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size=cfg["countdown_font_size"], color=cfg["countdown_color"],
            size_hint=(1, None), height=60, halign="center", valign="middle",
        )
        inner.add_widget(self._tutorial_label)

        # Click-to-skip hint
        inner.add_widget(Label(
            text="Click to skip",
            font_size="14sp", color=(0.5, 0.5, 0.5, 0.7),
            size_hint=(1, None), height=20, halign="center", valign="middle",
        ))

        overlay.add_widget(inner)
        self._play_area.add_widget(overlay)
        self._tutorial_overlay = overlay
        self._tutorial_clickable = True

        def _tick_tutorial(dt):
            self._tutorial_countdown -= dt
            if self._tutorial_countdown <= 0:
                self._tutorial_countdown = 0
            count = max(1, int(math.ceil(self._tutorial_countdown)))
            self._tutorial_label.text = str(count)

        self._clocks.append(Clock.schedule_interval(_tick_tutorial, 0.1))

        self._tutorial_timer = Clock.schedule_once(self._remove_tutorial_and_start, TUTORIAL_OVERLAY_SECONDS)

    def _skip_tutorial(self):
        """Skip the tutorial overlay and start immediately."""
        self._tutorial_clickable = False
        if hasattr(self, '_tutorial_timer') and self._tutorial_timer:
            try:
                self._tutorial_timer.cancel()
            except Exception:
                pass
        self._remove_tutorial_and_start(0)

    def _remove_tutorial_and_start(self, dt):
        self._tutorial_clickable = False
        if hasattr(self, "_tutorial_overlay") and self._tutorial_overlay:
            if self._tutorial_overlay.parent:
                self._tutorial_overlay.parent.remove_widget(self._tutorial_overlay)
        self._tutorial_overlay = None
        self._start_game()

    # ------------------------------------------------------------------
    # Game Start & Loop
    # ------------------------------------------------------------------

    def _start_game(self):
        """Initialize game state and start the game loop."""
        heroines = []
        for i, cn in enumerate(self._selected_heroines):
            stats = HEROINE_STATS.get(cn, ("Balanced", 10, 1.2, 120, 8, "melee"))
            name = self._heroine_name(cn)
            h = HeroineUnit(cn, name, stats, i)
            heroines.append(h)

        self._game = HealHeroinesGame(heroines, self._paid_mode)
        self._game.start()
        self._game_active = True
        self._targeting_spell = None

        # Keyboard binding
        Window.bind(on_key_down=self._on_key_down)

        # Mouse tracking for spell tooltips
        Window.bind(mouse_pos=self._on_mouse_move)

        # Tooltip label (reused, shown/hidden on hover)
        self._tooltip_label = Label(
            text="",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="11sp",
            color=(1, 1, 1, 0.95),
            halign="left", valign="top",
            size_hint=(None, None),
            markup=True,
            opacity=0,
        )
        self._tooltip_label.bind(size=self._tooltip_label.setter("text_size"))
        self._root.add_widget(self._tooltip_label)

        # Ability cooldown timer labels (one per heroine, positioned left of icon)
        # Remove old labels from previous game before creating new ones
        if hasattr(self, '_ability_timers'):
            for old_lbl in self._ability_timers:
                if old_lbl.parent:
                    old_lbl.parent.remove_widget(old_lbl)
        self._ability_timers = []
        for i in range(4):
            lbl = Label(
                text="",
                font_name=game_assets.font_path("Neuton-Bold.ttf"),
                font_size="11sp",
                color=(0.9, 0.85, 0.7, 1),
                size_hint=(None, None),
                size=(60, 20),
                halign="right", valign="middle",
                pos=(0, 0),
            )
            lbl.bind(size=lbl.setter("text_size"))
            self._play_area.add_widget(lbl)
            self._ability_timers.append(lbl)

        # Main game tick
        self._clocks.append(Clock.schedule_interval(self._game_tick, 1 / 60.0))

    def _game_tick(self, dt):
        """Main game loop."""
        if not self._game_active or not self._game or self._paused:
            return True  # keep clock alive but skip update

        self._game.update(dt)

        # Update HUD
        g = self._game
        self._wave_label.text = f"Wave: {g.current_wave}"
        alive_enemies = sum(1 for e in g.enemies if e.alive)
        self._enemies_label.text = f"Enemies: {alive_enemies}"
        mins = int(g.elapsed_time // 60)
        secs = int(g.elapsed_time % 60)
        self._timer_label.text = f"{mins}:{secs:02d}"

        # Update spell points
        points = g._spell_points
        if points > 0:
            self._points_label.text = f"{points}pts"
        else:
            self._points_label.text = ""

        # Update ability cooldown timers
        for i, h in enumerate(g.heroines):
            lbl = self._ability_timers[i]
            if not h.alive or not h._ability_cfg:
                lbl.text = ""
            elif h.ability_ready:
                lbl.text = "Ready"
                lbl.color = (0.35, 0.85, 0.35, 1)
            else:
                cd = max(0, h._ability_cooldown)
                lbl.text = f"{cd:.1f}s"
                lbl.color = (1.0, 0.85, 0.15, 1)  # yellow
            # Position to the left of the heroine icon
            x = HEROINE_X_POSITION * Window.width
            y = HEROINE_Y_POSITIONS[h.position_index] * self._play_area.height
            hs = HEROINE_ICON_SIZE / 2
            lbl.pos = (x - hs - ABILITY_ICON_SIZE[0] - 105, y - 10)

        # Spawn FX for recently killed enemies
        if g._recent_deaths:
            play_h = self._play_area.height
            for enemy in g._recent_deaths:
                ex = enemy.x * Window.width
                ey = enemy.y * play_h
                self._spawn_enemy_death_fx(enemy, (ex, ey + self._play_area.y))
            g._recent_deaths.clear()

        # Spawn floating damage numbers
        if g._pending_damage_numbers:
            play_h = self._play_area.height
            for d in g._pending_damage_numbers:
                self._spawn_damage_number(d, play_h)
            g._pending_damage_numbers.clear()

        # Redraw
        self._draw_projectiles()
        self._update_spell_buttons()

        # Check level-up pending (wave complete, player needs to choose heroine)
        if g._level_up_pending and not self._paused:
            self._paused = True
            self._show_level_up_modal()

        # Check game over
        if g.game_over:
            self._end_game()
            return False

        return True

    def _show_level_up_modal(self):
        """Show a modal letting the player pick one living heroine to level up."""
        if not self._game:
            return

        alive = [h for h in self._game.heroines if h.alive]
        if len(alive) == 0:
            self._paused = False
            return

        cfg = self._cfg.get("arrival_modal", {})
        content = BoxLayout(orientation="vertical", padding=16, spacing=10)

        # Title
        content.add_widget(Label(
            text=f"Wave {self._game.current_wave} Complete!",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="24sp", color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=36, halign="center", valign="middle",
        ))
        content.add_widget(Label(
            text="Choose a heroine to level up (+10% stats):",
            font_size="16sp", color=(0.82, 0.78, 0.72, 1),
            size_hint=(1, None), height=28, halign="center", valign="middle",
        ))

        # Heroine buttons
        for h in alive:
            hp_pct = h.hp_pct
            hp_color = (0.2, 0.85, 0.3, 1) if hp_pct >= 0.8 else (
                1.0, 0.65, 0.0, 1) if hp_pct >= 0.5 else (
                1.0, 0.85, 0.2, 1) if hp_pct >= 0.2 else (1.0, 0.15, 0.15, 1)

            row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=44, spacing=6)

            # Name + HP
            info = Label(
                text=f"{h.name} ({h.role})  HP: {h.current_hp:.0f}/{h.max_hp:.0f}",
                font_name=game_assets.font_path("Neuton-Bold.ttf"),
                font_size="15sp", color=hp_color,
                size_hint=(0.70, 1), halign="left", valign="middle",
                shorten=True, shorten_from="right",
            )
            info.bind(size=info.setter("text_size"))
            row.add_widget(info)

            # Preview of level-up
            preview_atk = h._base_atk * (1.0 + LEVEL_UP_BONUS_PCT)
            preview_hp = h.max_hp * (1.0 + LEVEL_UP_BONUS_PCT)
            preview = Label(
                text=f"ATK {h._base_atk:.0f}-{preview_atk:.0f}  HP {h.max_hp:.0f}-{preview_hp:.0f}",
                font_size="11sp", color=(0.55, 0.50, 0.65, 1),
                size_hint=(0.30, 1), halign="right", valign="middle",
                shorten=True,
            )
            preview.bind(size=preview.setter("text_size"))
            row.add_widget(preview)

            btn = Button(
                text="Level Up!",
                font_size="13sp", size_hint=(0.25, 1),
                background_normal="", background_color=(0.45, 0.35, 0.60, 0.90),
                color=(1, 1, 1, 1),
            )
            btn.bind(on_release=lambda _, hero=h: self._on_level_up_choose(hero))
            row.add_widget(btn)

            content.add_widget(row)

        self._level_up_popup = Popup(
            title="", content=content,
            size_hint=(0.55, 0.18 + 0.06 * len(alive)),
            background_color=(0.08, 0.06, 0.16, 0.97),
            auto_dismiss=False,
        )
        self._level_up_popup.open()

    def _on_level_up_choose(self, heroine: HeroineUnit):
        """Player chose a heroine to level up."""
        if hasattr(self, '_level_up_popup') and self._level_up_popup:
            self._level_up_popup.dismiss()
            self._level_up_popup = None

        if self._game:
            self._game.apply_level_up(heroine)
            # Green burst FX on the leveled-up heroine
            SfxManager.play("hth_levelup")
            self._spawn_level_up_fx(heroine)

        self._paused = False

    def _draw_projectiles(self):
        """Draw heroines (icons + health bars), enemies, and projectiles."""
        if not self._game:
            return

        bar_cfg = self._cfg["health_bar"]
        play_w = self._play_area.width
        play_h = self._play_area.height

        self._play_area.canvas.after.clear()

        with self._play_area.canvas.after:
            # ── Heroines (icons + health bars) ──
            for h in self._game.heroines:
                if not h.alive:
                    continue
                x = HEROINE_X_POSITION * Window.width
                y = HEROINE_Y_POSITIONS[h.position_index] * play_h

                # Draw heroine idle image (or fallback colored rect)
                hs = HEROINE_ICON_SIZE / 2
                idle_path = get_heroine_idle_path(h.card_number)
                if idle_path:
                    if h.card_number not in self._heroine_textures:
                        try:
                            self._heroine_textures[h.card_number] = CoreImage(idle_path).texture
                        except Exception:
                            self._heroine_textures[h.card_number] = None
                    tex = self._heroine_textures.get(h.card_number)
                    if tex:
                        Color(1, 1, 1, 1)
                        Rectangle(
                            texture=tex,
                            pos=(x - hs, y - hs),
                            size=(HEROINE_ICON_SIZE, HEROINE_ICON_SIZE),
                        )
                    else:
                        # Fallback colored rect
                        Color(0.15, 0.12, 0.25, 0.80)
                        RoundedRectangle(
                            pos=(x - hs, y - hs),
                            size=(HEROINE_ICON_SIZE, HEROINE_ICON_SIZE),
                            radius=[8],
                        )
                else:
                    # Fallback colored rect
                    Color(0.15, 0.12, 0.25, 0.80)
                    RoundedRectangle(
                        pos=(x - hs, y - hs),
                        size=(HEROINE_ICON_SIZE, HEROINE_ICON_SIZE),
                        radius=[8],
                    )

                # Heroine name below icon
                Color(1, 1, 1, 1)

                # HP bar bg
                bar_w = bar_cfg["width"]
                bar_h = bar_cfg["height"]
                bar_x = x - bar_w / 2
                bar_y = y + hs + 8

                Color(*bar_cfg["bg_color"])
                Rectangle(pos=(bar_x, bar_y), size=(bar_w, bar_h))

                # HP bar fill
                pct = h.hp_pct
                if pct >= 0.8:
                    Color(*bar_cfg["green"])
                elif pct >= 0.5:
                    Color(*bar_cfg["orange"])
                elif pct >= 0.2:
                    Color(*bar_cfg["yellow"])
                else:
                    Color(*bar_cfg["red"])
                Rectangle(pos=(bar_x, bar_y), size=(bar_w * pct, bar_h))

                # Shield indicators
                if h.melee_shield_remaining > 0:
                    Color(1.0, 0.55, 0.1, 0.6)
                    RoundedRectangle(
                        pos=(x - hs - 3, y - hs - 3),
                        size=(HEROINE_ICON_SIZE + 6, HEROINE_ICON_SIZE + 6),
                        radius=[10],
                    )
                if h.magic_shield_remaining > 0:
                    Color(0.3, 0.4, 1.0, 0.6)
                    RoundedRectangle(
                        pos=(x - hs - 3, y - hs - 3),
                        size=(HEROINE_ICON_SIZE + 6, HEROINE_ICON_SIZE + 6),
                        radius=[10],
                    )

                # Targeting glow (green pulse on eligible heroines)
                if self._targeting_spell and h.alive:
                    pulse = 0.3 + 0.3 * abs(math.sin(self._game.elapsed_time * 4.0))
                    Color(0.15, 0.85, 0.25, pulse)
                    RoundedRectangle(
                        pos=(x - hs - 4, y - hs - 4),
                        size=(HEROINE_ICON_SIZE + 8, HEROINE_ICON_SIZE + 8),
                        radius=[10],
                    )

                # Taunt indicator (orange glow when taunting)
                if h.taunt_remaining > 0:
                    pulse_t = 0.2 + 0.15 * abs(math.sin(self._game.elapsed_time * 5.0))
                    Color(1.0, 0.55, 0.1, 0.4 + pulse_t)
                    RoundedRectangle(
                        pos=(x - hs - 6, y - hs - 6),
                        size=(HEROINE_ICON_SIZE + 12, HEROINE_ICON_SIZE + 12),
                        radius=[12],
                    )

                # Rally indicator (golden glow when rally is active)
                if h.rally_remaining > 0:
                    pulse_r = 0.15 + 0.10 * abs(math.sin(self._game.elapsed_time * 3.0))
                    Color(1.0, 0.85, 0.15, 0.3 + pulse_r)
                    RoundedRectangle(
                        pos=(x - hs - 5, y - hs - 5),
                        size=(HEROINE_ICON_SIZE + 10, HEROINE_ICON_SIZE + 10),
                        radius=[10],
                    )

                # Ability icon indicator (left of heroine, not overlapping)
                if h._ability_cfg:
                    icon_path = get_ability_icon_path(h.role)
                    if icon_path:
                        if h.role not in self._ability_textures:
                            try:
                                self._ability_textures[h.role] = CoreImage(icon_path).texture
                            except Exception:
                                self._ability_textures[h.role] = None
                        tex = self._ability_textures.get(h.role)
                        if tex:
                            iw, ih = ABILITY_ICON_SIZE
                            # Position to the left of the heroine icon
                            icon_x = x - hs - iw - 28
                            icon_y = y - ih / 2
                            # Dim slightly when on cooldown
                            alpha = 1.0 if h.ability_ready else 0.45
                            Color(1, 1, 1, alpha)
                            Rectangle(texture=tex, pos=(icon_x, icon_y), size=(iw, ih))
                    else:
                        # Fallback: small colored ring (bottom-right, as before)
                        ring_r = ABILITY_RING_SIZE
                        ring_cx = x + hs - ring_r - 4
                        ring_cy = y - hs + ring_r + 4
                        if h.ability_ready:
                            Color(*ABILITY_RING_COLOR)
                        else:
                            Color(*ABILITY_RING_COOLDOWN)
                        Ellipse(pos=(ring_cx - ring_r, ring_cy - ring_r),
                                size=(ring_r * 2, ring_r * 2))

                Color(1, 1, 1, 1)  # reset color after ability icon/ring

                # Low-HP warning fireworks (red particles orbiting when < 20% HP)
                if pct < 0.20:
                    t = self._game.elapsed_time
                    urgency = 1.0 - pct / 0.20  # 0-1 scale, more urgent at lower HP
                    num_particles = 10
                    for pi in range(num_particles):
                        # Each particle has unique speed and orbital radius
                        angle = (t * (2.5 + pi * 0.7) + pi * 2 * math.pi / num_particles) % (2 * math.pi)
                        r = hs + 8 + math.sin(t * 3.0 + pi) * 4 * urgency
                        px = x + math.cos(angle) * r
                        py = y + math.sin(angle) * r
                        # Pulse alpha with time per particle
                        alpha = 0.5 + 0.5 * math.sin(t * 8.0 + pi * 1.7) * urgency
                        Color(1.0, 0.08, 0.05, max(0.1, alpha))
                        dot_s = 3 + urgency * 2
                        Ellipse(pos=(px - dot_s / 2, py - dot_s / 2),
                                size=(dot_s, dot_s))

                Color(1, 1, 1, 1)

            # ── Enemies (images via textures, fallback to colored rects) ──
            for e in self._game.enemies:
                if not e.alive:
                    continue
                x = e.x * Window.width
                y = e.y * play_h
                ew, eh = ENEMY_BLOCK_SIZE

                # Elite glow behind
                if e.is_elite:
                    Color(1.0, 0.2, 0.2, 0.3)
                    RoundedRectangle(pos=(x - ew / 2 - 4, y - eh / 2 - 4),
                                     size=(ew + 8, eh + 8), radius=[4])

                # Try enemy image first
                img_path = get_enemy_image_path(e.enemy_type)
                if img_path:
                    if e.enemy_type not in self._enemy_textures:
                        try:
                            self._enemy_textures[e.enemy_type] = CoreImage(img_path).texture
                        except Exception:
                            self._enemy_textures[e.enemy_type] = None
                    tex = self._enemy_textures.get(e.enemy_type)
                    if tex:
                        Color(1, 1, 1, 1)
                        Rectangle(texture=tex, pos=(x - ew / 2, y - eh / 2), size=(ew, eh))
                    else:
                        # Fallback colored rect
                        if e.dmg_type == "magic":
                            Color(0.25, 0.35, 0.80, 0.85)
                        else:
                            Color(0.70, 0.25, 0.15, 0.85)
                        RoundedRectangle(pos=(x - ew / 2, y - eh / 2),
                                         size=(ew, eh), radius=[4])
                else:
                    # Fallback colored rect
                    if e.dmg_type == "magic":
                        Color(0.25, 0.35, 0.80, 0.85)
                    else:
                        Color(0.70, 0.25, 0.15, 0.85)
                    RoundedRectangle(pos=(x - ew / 2, y - eh / 2),
                                     size=(ew, eh), radius=[4])

                # Focus indicator (red crosshair glow when player-designated target)
                if self._game.focus_enemy is e:
                    pulse_f = 0.2 + 0.15 * abs(math.sin(self._game.elapsed_time * 6.0))
                    Color(1.0, 0.2, 0.2, 0.35 + pulse_f)
                    RoundedRectangle(
                        pos=(x - ew / 2 - 5, y - eh / 2 - 5),
                        size=(ew + 10, eh + 10),
                        radius=[6],
                    )
                    # Also draw a bullseye ring
                    Color(1.0, 0.3, 0.3, 0.5 + pulse_f * 0.5)
                    ring_s = 16
                    ring_cx = x
                    ring_cy = y
                    Line(circle=(ring_cx, ring_cy, ring_s, 0, 360), width=2)

                # ── Enemy Health Bar ──
                bar_w = ENEMY_HEALTH_BAR_WIDTH
                bar_h = ENEMY_HEALTH_BAR_HEIGHT
                bar_x = x - bar_w / 2
                bar_y = y + eh / 2 + 4  # Position above the enemy sprite

                # Bar background
                Color(*ENEMY_HP_BAR_BG)
                Rectangle(pos=(bar_x, bar_y), size=(bar_w, bar_h))

                # Bar fill (same color logic as heroines)
                pct_e = e.hp_pct
                if pct_e >= 0.8:
                    Color(*HP_BAR_GREEN)
                elif pct_e >= 0.5:
                    Color(*HP_BAR_ORANGE)
                elif pct_e >= 0.2:
                    Color(*HP_BAR_YELLOW)
                else:
                    Color(*HP_BAR_RED)
                Rectangle(pos=(bar_x, bar_y), size=(bar_w * pct_e, bar_h))

                Color(1, 1, 1, 1)

            # ── Projectiles ──
            for proj in self._game.projectiles:
                fx, fy = proj["from"]
                t = proj["progress"]

                # Switching projectiles: two-segment path (decoy then real target)
                switch_target = proj.get("_switch_target")
                if switch_target and switch_target.alive:
                    switch_pt = proj.get("_switch_point", 0.65)
                    decoy_x = HEROINE_X_POSITION
                    decoy_y = HEROINE_Y_POSITIONS[switch_target.position_index]
                    if t < switch_pt:
                        # Segment 1: from enemy → decoy heroine
                        seg_t = t / switch_pt
                        px = fx + (decoy_x - fx) * seg_t
                        py = fy + (decoy_y - fy) * seg_t
                    else:
                        # Segment 2: from switch-point position → real target
                        seg_t = (t - switch_pt) / (1.0 - switch_pt)
                        # Position at switch point
                        sw_x = fx + (decoy_x - fx) * 1.0
                        sw_y = fy + (decoy_y - fy) * 1.0
                        tx, ty = proj["to"]
                        px = sw_x + (tx - sw_x) * seg_t
                        py = sw_y + (ty - sw_y) * seg_t
                else:
                    # Normal: linear interpolation from → to
                    tx, ty = proj["to"]
                    px = fx + (tx - fx) * t
                    py = fy + (ty - fy) * t

                # Arc trajectory
                arc = proj.get("arc_height", 0.0)
                if arc != 0.0:
                    py += arc * math.sin(t * math.pi)

                px_abs = px * Window.width
                py_abs = py * play_h

                # Color: switching gets hot pink, otherwise magic/melee
                if switch_target:
                    Color(*SWITCH_PROJECTILE_COLOR)
                elif proj["dmg_type"] == "magic":
                    Color(*MAGIC_PROJECTILE_COLOR)
                else:
                    Color(*MELEE_PROJECTILE_COLOR)

                scale = proj.get("bullet_scale", 1.0)
                pw = PROJECTILE_SIZE[0] * scale
                ph = PROJECTILE_SIZE[1] * scale
                Rectangle(pos=(px_abs - pw / 2, py_abs - ph / 2), size=(pw, ph))
                Color(1, 1, 1, 1)

    # ------------------------------------------------------------------
    # Spell Bar & Targeting
    # ------------------------------------------------------------------

    def _update_spell_buttons(self):
        """Update spell button appearance based on cooldowns/locks."""
        if not self._game:
            return
        btn_cfg = self._cfg["spell_button"]

        for i, (container, spell) in enumerate(zip(self._spell_buttons, self._game.spells)):
            scfg = SPELLS[spell.spell_id]
            wave = self._game.current_wave
            is_locked = spell.unlocked_at_wave > wave
            is_targeting = (self._targeting_spell is spell)

            # Update background rect color (just swap rgba on persistent Color)
            if is_locked:
                bg = btn_cfg["locked_color"]
            elif is_targeting:
                bg = btn_cfg["targeting_color"]
            elif not spell.is_ready:
                bg = btn_cfg["cooldown_color"]
            else:
                bg = btn_cfg["available_color"]

            if hasattr(container, '_bg_color'):
                container._bg_color.rgba = bg

            # Update image tint
            if hasattr(container, '_spell_image'):
                if is_locked:
                    container._spell_image.color = (0.25, 0.23, 0.25, 0.7)
                elif is_targeting:
                    container._spell_image.color = (1, 1, 0.85, 1)
                elif not spell.is_ready:
                    container._spell_image.color = (0.35, 0.33, 0.35, 0.75)
                else:
                    container._spell_image.color = (1, 1, 1, 1)

            # Update cooldown label
            if hasattr(container, '_cd_label'):
                if is_locked:
                    container._cd_label.text = f"Wave {spell.unlocked_at_wave}"
                    container._cd_label.color = (0.5, 0.48, 0.52, 1)
                elif is_targeting:
                    container._cd_label.text = "Click\nHeroine"
                    container._cd_label.color = (1, 1, 0.7, 1)
                elif not spell.is_ready:
                    cd_sec = max(0, spell.current_cooldown)
                    container._cd_label.text = f"{cd_sec:.1f}s"
                    container._cd_label.color = (0.7, 0.68, 0.72, 1)
                else:
                    container._cd_label.text = scfg["name"] if hasattr(container._cd_label, 'font_size') else "Ready"
                    container._cd_label.color = (1, 1, 1, 0.8)

            # Update hotkey label
            if hasattr(container, '_hotkey_label'):
                container._hotkey_label.color = (0, 0, 0, 0.85) if is_targeting else (1, 1, 1, 0.9)

            # Show/hide "+" upgrade button and progress bar
            if hasattr(container, '_upgrade_btn'):
                points = self._game._spell_points if self._game else 0
                lvl = spell.level
                cost = self._game.get_upgrade_cost(lvl) if self._game else 20
                can_up = points >= cost
                if can_up and not is_locked:
                    container._upgrade_btn.opacity = 1
                    container._upgrade_btn.disabled = False
                    container._upgrade_btn.text = f"+{cost}"
                    # Widen button to fit cost text
                    container._upgrade_btn.size = (max(44, 18 + len(str(cost)) * 7), 24)
                else:
                    container._upgrade_btn.opacity = 0
                    container._upgrade_btn.disabled = True

            # Update progress bar (points toward next upgrade)
            if hasattr(container, '_prog_fill_rect'):
                points = self._game._spell_points if self._game else 0
                lvl = spell.level
                cost = self._game.get_upgrade_cost(lvl) if self._game else 20
                if cost > 0 and not is_locked:
                    pct = min(1.0, points / max(1, cost))
                else:
                    pct = 0.0
                container._upgrade_progress = pct
                container._prog_fill_rect.size = (container.size[0] * pct, 4)
                # Hide entire bar when spell is locked
                alpha = 0.0 if is_locked else 0.7
                container._prog_bg_color.a = alpha
                # Color: green when full, blue when charging
                if pct >= 1.0:
                    container._prog_fill_color.rgba = (0.25, 0.60, 0.25, 0.85)
                else:
                    container._prog_fill_color.rgba = (0.25, 0.40, 0.70, 0.75)

    def _on_upgrade_spell(self, spell_id: str):
        """Handle clicking the '+' upgrade button on a spell."""
        if not self._game:
            return
        if self._game.upgrade_spell(spell_id):
            self._update_spell_buttons()

    def _spawn_spell_fx(self, spell, target):
        """Spawn particle effects for a spell cast."""
        try:
            x = HEROINE_X_POSITION * Window.width
            y = HEROINE_Y_POSITIONS[target.position_index] * self._play_area.height

            # Lower the FX closer to the heroine icon center
            y_offset = -HEROINE_ICON_SIZE * 0.5

            # Healing Rain: spawn above so particles fall down like rain
            if spell.spell_id == "healing_rain":
                y_offset = HEROINE_ICON_SIZE * 0.6

            pos = (x, y + self._play_area.y + y_offset)

            spell_cfg = SPELLS[spell.spell_id]
            fx_cfg = spell_cfg.get("fx", {})
            if not fx_cfg:
                return

            # Healing Rain FX lasts as long as the HOT duration
            if spell.spell_id == "healing_rain":
                hot_duration = spell_cfg.get("hot_duration", 4.0)
                fx_cfg = dict(fx_cfg, lifespan=hot_duration, fade_start=0.7)
                fx_cleanup = hot_duration + 0.5
            else:
                fx_cleanup = 2.0

            overlay = Widget(size=Window.size, pos=(0, 0))
            Window.add_widget(overlay)
            burst = ClickEffectBurst(fx_cfg, pos, overlay)
            ClickEffectManager._active_bursts.append(burst)
            Clock.schedule_once(lambda dt: Window.remove_widget(overlay), fx_cleanup)

            # Major Heal: also FX on adjacent heroines
            if spell.spell_id == "major_heal" and self._game:
                idx = target.position_index
                for offset in [-1, 1]:
                    adj_idx = idx + offset
                    if 0 <= adj_idx < len(self._game.heroines):
                        adj = self._game.heroines[adj_idx]
                        if adj.alive:
                            adj_y = HEROINE_Y_POSITIONS[adj.position_index] * self._play_area.height
                            adj_pos = (x, adj_y + self._play_area.y + y_offset)
                            adj_overlay = Widget(size=Window.size, pos=(0, 0))
                            Window.add_widget(adj_overlay)
                            small_fx = dict(fx_cfg, particle_count=20)
                            adj_burst = ClickEffectBurst(small_fx, adj_pos, adj_overlay)
                            ClickEffectManager._active_bursts.append(adj_burst)
                            Clock.schedule_once(lambda dt, w=adj_overlay: Window.remove_widget(w), 2.0)
        except Exception:
            pass  # FX are non-critical

    def _spawn_ability_fx(self, heroine: HeroineUnit):
        """Spawn visual FX when a heroine uses her class ability."""
        try:
            role = heroine.role
            ability = HEROINE_ABILITIES.get(role)
            if not ability:
                return

            x = HEROINE_X_POSITION * Window.width
            y = HEROINE_Y_POSITIONS[heroine.position_index] * self._play_area.height
            pos = (x, y + self._play_area.y)

            fx_type = ability.get("fx_type", "")
            fx_color = ability.get("fx_color", (1.0, 1.0, 1.0, 0.8))

            if fx_type in ("shield_flash", "pulse", "glow"):
                # Burst FX on the heroine
                fx_cfg = {
                    "primary_color": fx_color,
                    "secondary_color": (*fx_color[:3], 0.4),
                    "particle_count": 30,
                    "lifespan": 0.6,
                    "fade_start": 0.3,
                    "speed": 120,
                }
                overlay = Widget(size=Window.size, pos=(0, 0))
                Window.add_widget(overlay)
                burst = ClickEffectBurst(fx_cfg, pos, overlay)
                ClickEffectManager._active_bursts.append(burst)
                Clock.schedule_once(lambda dt: Window.remove_widget(overlay), 2.0)

                # For pulse/heal effects (Caster): also burst on all heroines
                if fx_type == "pulse" and self._game:
                    for h in self._game.heroines:
                        if h.alive and h is not heroine:
                            hy = HEROINE_Y_POSITIONS[h.position_index] * self._play_area.height
                            hpos = (x, hy + self._play_area.y)
                            small_fx = {
                                "primary_color": fx_color,
                                "secondary_color": (*fx_color[:3], 0.3),
                                "particle_count": 12,
                                "lifespan": 0.4,
                                "fade_start": 0.2,
                                "speed": 80,
                            }
                            h_overlay = Widget(size=Window.size, pos=(0, 0))
                            Window.add_widget(h_overlay)
                            h_burst = ClickEffectBurst(small_fx, hpos, h_overlay)
                            ClickEffectManager._active_bursts.append(h_burst)
                            Clock.schedule_once(lambda dt, w=h_overlay: Window.remove_widget(w), 2.0)

            elif fx_type == "slash":
                # Purple slash on the weakest enemy - draw in next frame since target is already hit
                fx_cfg = {
                    "primary_color": fx_color,
                    "secondary_color": (*fx_color[:3], 0.4),
                    "particle_count": 20,
                    "lifespan": 0.5,
                    "fade_start": 0.25,
                    "speed": 150,
                }
                # Use default center position - the slash appears on the heroine
                overlay = Widget(size=Window.size, pos=(0, 0))
                Window.add_widget(overlay)
                burst = ClickEffectBurst(fx_cfg, pos, overlay)
                ClickEffectManager._active_bursts.append(burst)
                Clock.schedule_once(lambda dt: Window.remove_widget(overlay), 2.0)

            elif fx_type == "triple_arrow":
                # Just a brief burst on the archer
                fx_cfg = {
                    "primary_color": fx_color,
                    "secondary_color": (*fx_color[:3], 0.4),
                    "particle_count": 18,
                    "lifespan": 0.4,
                    "fade_start": 0.2,
                    "speed": 100,
                }
                overlay = Widget(size=Window.size, pos=(0, 0))
                Window.add_widget(overlay)
                burst = ClickEffectBurst(fx_cfg, pos, overlay)
                ClickEffectManager._active_bursts.append(burst)
                Clock.schedule_once(lambda dt: Window.remove_widget(overlay), 2.0)

        except Exception:
            pass  # FX are non-critical

    # ── Damage number colors by type ──
    _DMG_COLORS = {
        "melee": (0.95, 0.45, 0.10, 1.0),    # orange
        "magic": (0.25, 0.50, 0.95, 1.0),    # blue
        "backstab": (0.60, 0.25, 0.85, 1.0), # purple
    }

    def _spawn_damage_number(self, d: dict, play_h: float):
        """Create a floating damage number label above an enemy."""
        try:
            amount = d["amount"]
            dmg_type = d.get("dmg_type", "melee")
            color = self._DMG_COLORS.get(dmg_type, self._DMG_COLORS["melee"])

            # Screen position (start at top edge of enemy, not center)
            sx = d["pos"][0] * Window.width
            sy = d["pos"][1] * play_h + self._play_area.y + ENEMY_BLOCK_SIZE[1] / 2 - 8

            lbl = Label(
                text=str(int(amount)),
                font_name=game_assets.font_path("Neuton-Bold.ttf"),
                font_size="16sp",
                color=color,
                size_hint=(None, None),
                size=(50, 24),
                pos=(sx - 25, sy),
                halign="center", valign="middle",
                bold=True,
            )
            lbl.bind(size=lbl.setter("text_size"))
            self._root.add_widget(lbl)

            # Animate: float upward and fade out over 1.0s
            # Use chained schedule_once to avoid runaway clocks on cleanup
            start_y = sy
            elapsed = [0.0]
            def _step(dt):
                if lbl.parent is None:
                    return  # already removed
                elapsed[0] += dt
                t = elapsed[0]
                if t >= 1.0:
                    lbl.parent.remove_widget(lbl)
                    return
                lbl.pos = (lbl.pos[0], start_y + t * 20)
                if t > 0.6:
                    lbl.opacity = max(0.0, 1.0 - (t - 0.6) / 0.4)
                Clock.schedule_once(_step, 1 / 60.0)

            Clock.schedule_once(_step, 1 / 60.0)
        except Exception:
            pass  # non-critical

    def _spawn_enemy_death_fx(self, enemy: EnemyUnit, pos: tuple):
        """Spawn a particle burst when an enemy dies. Orange for melee, blue for magic."""
        try:
            if enemy.dmg_type == "magic":
                primary = (0.20, 0.40, 0.95, 1.0)
                secondary = (0.35, 0.55, 1.0, 0.6)
            else:
                primary = (0.95, 0.45, 0.10, 1.0)
                secondary = (1.0, 0.60, 0.25, 0.6)

            fx_cfg = {
                "primary_color": primary,
                "secondary_color": secondary,
                "particle_count": 18 if enemy.is_elite else 12,
                "lifespan": 0.5,
                "fade_start": 0.25,
                "speed": 110 if enemy.is_elite else 80,
            }
            overlay = Widget(size=Window.size, pos=(0, 0))
            Window.add_widget(overlay)
            burst = ClickEffectBurst(fx_cfg, pos, overlay)
            ClickEffectManager._active_bursts.append(burst)
            Clock.schedule_once(lambda dt: Window.remove_widget(overlay), 2.0)
        except Exception:
            pass  # FX are non-critical

    def _spawn_level_up_fx(self, heroine: HeroineUnit):
        """Spawn a green glow particle burst when a heroine levels up."""
        try:
            x = HEROINE_X_POSITION * Window.width
            y = HEROINE_Y_POSITIONS[heroine.position_index] * self._play_area.height
            pos = (x, y + self._play_area.y)

            fx_cfg = {
                "primary_color": (0.15, 0.90, 0.30, 1.0),
                "secondary_color": (0.35, 1.0, 0.55, 0.7),
                "particle_count": 40,
                "lifespan": 0.8,
                "fade_start": 0.4,
                "speed": 140,
            }
            overlay = Widget(size=Window.size, pos=(0, 0))
            Window.add_widget(overlay)
            burst = ClickEffectBurst(fx_cfg, pos, overlay)
            ClickEffectManager._active_bursts.append(burst)
            Clock.schedule_once(lambda dt: Window.remove_widget(overlay), 2.5)
        except Exception:
            pass  # FX are non-critical

    def _activate_spell(self, spell: Spell):
        """Handle spell button click or hotkey press."""
        if not self._game:
            return
        wave = self._game.current_wave
        if spell.unlocked_at_wave > wave:
            return
        if not spell.is_ready:
            return

        # If already targeting this spell, cancel
        if self._targeting_spell is spell:
            self._targeting_spell = None
        else:
            self._targeting_spell = spell

        self._update_spell_buttons()

    def _on_spell_click(self, spell_id: str):
        """Kivy button callback for spell bar."""
        if not self._game:
            return
        for spell in self._game.spells:
            if spell.spell_id == spell_id:
                self._activate_spell(spell)
                return

    def _on_spell_click_container(self, spell_id: str, touch):
        """Handle touch on the image-based spell container."""
        if not self._game or not self._game_active:
            return
        # Find the container that was touched
        for i, (container, spell) in enumerate(zip(self._spell_buttons, self._game.spells)):
            if spell.spell_id == spell_id:
                if container.collide_point(*touch.pos):
                    self._activate_spell(spell)
                return

    # ------------------------------------------------------------------
    # Spell Tooltips (hover over spell buttons)
    # ------------------------------------------------------------------

    _TOOLTIP_BG = (0.06, 0.05, 0.14, 0.93)

    def _on_mouse_move(self, window, pos):
        """Track mouse position and show/hide spell tooltips."""
        if not hasattr(self, '_tooltip_label') or not self._game_active or not self._game or self._paused:
            if hasattr(self, '_tooltip_label') and self._tooltip_label:
                self._tooltip_label.opacity = 0
            return

        # Check each spell container for hover
        hovered_sid = None
        for i, container in enumerate(self._spell_buttons):
            if container.collide_point(*container.to_widget(*pos)):
                if i < len(self._game.spells):
                    hovered_sid = self._game.spells[i].spell_id
                break

        if hovered_sid:
            self._show_spell_tooltip(hovered_sid, pos)
        else:
            self._tooltip_label.opacity = 0

    def _show_spell_tooltip(self, spell_id: str, mouse_pos: tuple):
        """Show a tooltip label near the mouse with spell info."""
        cfg = SPELLS[spell_id]
        wave = self._game.current_wave if self._game else 0
        is_locked = cfg["unlock_wave"] > wave

        # Get the actual Spell object for level-adjusted values
        spell_obj = None
        if self._game:
            for s in self._game.spells:
                if s.spell_id == spell_id:
                    spell_obj = s
                    break

        lines = [
            f"[b]{cfg['name']}[/b]  ({cfg['hotkey']})",
            f"Cooldown: {cfg['cooldown']}s",
        ]
        if is_locked:
            lines.append(f"[color=ff6666]Locked until Wave {cfg['unlock_wave']}[/color]")

        if cfg["effect_type"] == "heal":
            if spell_obj:
                min_p = spell_obj._effective_min_pct("heal_min_pct")
                max_p = spell_obj._effective_max_pct("heal_max_pct")
            else:
                min_p = cfg.get("heal_min_pct", 0)
                max_p = cfg.get("heal_max_pct", 0)
            lines.append(f"Heals {int(min_p*100)}-{int(max_p*100)}% HP")
            if spell_id == "major_heal":
                if spell_obj:
                    adj_min = spell_obj._effective_min_pct("adjacent_heal_min_pct")
                    adj_max = spell_obj._effective_max_pct("adjacent_heal_max_pct")
                else:
                    adj_min = cfg.get("adjacent_heal_min_pct", 0)
                    adj_max = cfg.get("adjacent_heal_max_pct", 0)
                lines.append(f"  adjacent: {int(adj_min*100)}-{int(adj_max*100)}%")
        elif cfg["effect_type"] == "hot":
            if spell_obj:
                min_p = spell_obj._effective_min_pct("hot_min_pct")
                max_p = spell_obj._effective_max_pct("hot_max_pct")
            else:
                min_p = cfg.get("hot_min_pct", 0)
                max_p = cfg.get("hot_max_pct", 0)
            lines.append(f"Restores {int(min_p*100)}-{int(max_p*100)}% over {cfg['hot_duration']}s")
        elif cfg["effect_type"] == "shield_melee":
            lines.append(f"-{int(cfg['shield_pct']*100)}% melee dmg for {cfg['shield_duration']}s")
        elif cfg["effect_type"] == "shield_magic":
            lines.append(f"-{int(cfg['shield_pct']*100)}% magic dmg for {cfg['shield_duration']}s")

        # Show level info if upgraded
        if spell_obj and spell_obj.level > 0:
            lvl = spell_obj.level
            cost = self._game.get_upgrade_cost(lvl) if self._game else "?"
            lines.append(f"[color=aaffaa]Lv.{lvl}  Next: {cost}pts[/color]")

        tooltip_text = "\n".join(lines)
        self._tooltip_label.text = tooltip_text
        self._tooltip_label.opacity = 1

        # Position above the mouse, constrained to window bounds
        tx = mouse_pos[0] + 14
        ty = mouse_pos[1] + 8
        # Ensure tooltip doesn't go off-screen right/top
        if tx + 200 > Window.width:
            tx = mouse_pos[0] - 200
        if ty + 120 > Window.height:
            ty = mouse_pos[1] - 120
        self._tooltip_label.pos = (tx, ty)

        # Draw background behind tooltip text
        self._tooltip_label.canvas.before.clear()
        with self._tooltip_label.canvas.before:
            Color(*self._TOOLTIP_BG)
            padding_h = 10
            padding_v = 6
            # Approximate size: ~160px wide, height based on line count
            h = 18 + len(lines) * 16
            w = 180
            RoundedRectangle(pos=(tx - padding_h, ty - padding_v),
                             size=(w, h), radius=[6])

    # ------------------------------------------------------------------
    # Hit Testing
    # ------------------------------------------------------------------

    def _hit_test_enemy(self, pos) -> EnemyUnit | None:
        """Check if a screen position hits a living enemy."""
        if not self._game:
            return None
        play_h = self._play_area.height
        ew, eh = ENEMY_BLOCK_SIZE
        for e in self._game.enemies:
            if not e.alive:
                continue
            ex = e.x * Window.width
            ey = e.y * play_h
            if abs(pos[0] - ex) < ew / 2 + 10 and abs(pos[1] - ey) < eh / 2 + 10:
                return e
        return None

    def _hit_test_heroine(self, pos) -> HeroineUnit | None:
        """Check if a screen position hits a living heroine icon."""
        if not self._game:
            return None
        for h in self._game.heroines:
            if not h.alive:
                continue
            x = HEROINE_X_POSITION * Window.width
            y = HEROINE_Y_POSITIONS[h.position_index] * self._play_area.height
            hs = HEROINE_ICON_SIZE / 2
            if abs(pos[0] - x) < hs * 1.5 and abs(pos[1] - y) < hs:
                return h
        return None

    # ------------------------------------------------------------------
    # Game End
    # ------------------------------------------------------------------

    def _end_game(self):
        """Game over: show results and persist stats."""
        self._game_active = False
        Window.unbind(on_key_down=self._on_key_down)

        # Immediately clear particles and projectiles
        ClickEffectManager.force_cleanup_all()
        if self._game:
            self._game.projectiles.clear()
        self._play_area.canvas.after.clear()

        g = self._game
        wave = g.wave_reached

        # -- HTH Secret: Cas + Tina + Liora + Elyse at Wave 5+ -> Castle Art --
        _HTH_SECRET_TEAM = {6, 7, 14, 20}  # Tina, Cassandra, Liora, Elyse
        _hth_secret_unlocked = False
        if wave >= 5 and set(self._selected_heroines) == _HTH_SECRET_TEAM:
            try:
                from card_economy import unlock_item, load_player_progress, mark_secret_completed
                from game.ui.collection_helper import set_full_art_variant, set_alt_art_enabled
                # Duplicate guard: only unlock the item if not already owned.
                # ALWAYS ensure collection.xml is configured and the Secrets menu
                # is visible, even if the player already had the reward from before.
                progress = load_player_progress()
                already_unlocked = "card_015_fullart_castle" in progress.get("unlocked_items", set())
                if not already_unlocked:
                    unlock_item("card_015_fullart_castle")
                # These are idempotent — safe to call every time
                set_full_art_variant(15, "card_015_fullart_castle.png")
                set_alt_art_enabled(15, True)
                # Mark the secret as completed for the Secrets menu
                # (use the correct secret_id from secrets_data.py)
                mark_secret_completed("secret_castle")
                _hth_secret_unlocked = True
            except Exception as e:
                print(f"[HTH Secret] Failed to grant castle art: {e}")

        # Award paid mode rewards
        rewards_granted = []
        if self._paid_mode:
            try:
                rewards_granted = grant_milestone_rewards(wave)
            except Exception:
                pass

        # Update stats
        try:
            increment_heal_game_stat("games_played")
            if self._paid_mode:
                increment_heal_game_stat("games_paid")
            increment_heal_game_stat("total_kills", g.total_kills)
            increment_heal_game_stat("total_healing", int(g.total_healing))
            if wave >= MAX_WAVE:
                increment_heal_game_stat("perfect_games")
            update_heal_game_high_wave(wave)
        except Exception:
            pass

        self._show_results_modal(wave, rewards_granted, _hth_secret_unlocked)

    def _show_results_modal(self, wave, rewards_granted, secret_unlocked=False):
        """Show end-of-game results popup."""
        cfg = self._cfg["results_modal"]
        content = BoxLayout(orientation="vertical", padding=[cfg["padding"], 12, cfg["padding"], 12],
                            spacing=16)

        # Title
        content.add_widget(Label(
            text="Heal the Heroines!",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size=cfg["title_font_size"], color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=48, halign="center", valign="top",
        ))

        # Wave reached
        content.add_widget(Label(
            text=f"Survived to Wave {wave}!",
            font_size="22sp", color=(1, 0.85, 0.2, 0.9),
            size_hint=(1, None), height=38, halign="center", valign="top",
        ))

        # Secret unlocked notification
        if secret_unlocked:
            content.add_widget(Label(
                text="* Secret Discovered: Amelia Castle Art!",
                font_size="20sp", color=(0.55, 0.25, 0.40, 1.0),
                size_hint=(1, None), height=38, halign="center", valign="top",
            ))

        # Heroine statuses
        if self._game:
            for h in self._game.heroines:
                status = "Alive" if h.alive else f"Dead ({h.hp_pct:.0%} HP)"
                content.add_widget(Label(
                    text=f"{h.name}: {status}",
                    font_size="18sp", color=(0.82, 0.78, 0.72, 1),
                    size_hint=(1, None), height=28, halign="center", valign="top",
                ))

        # Rewards
        if rewards_granted:
            reward_text = "Rewards Earned:\n" + "\n".join(f"  - {r['label']}" for r in rewards_granted)
            content.add_widget(Label(
                text=reward_text,
                font_size="18sp", color=(0.35, 0.85, 0.35, 1),
                size_hint=(1, None),
                height=28 * len(rewards_granted) + 34,
                halign="center", valign="top",
            ))
        elif self._paid_mode:
            content.add_widget(Label(
                text="No milestones reached this time.",
                font_size="18sp", color=(0.55, 0.50, 0.60, 1),
                size_hint=(1, None), height=28, halign="center", valign="top",
            ))
        else:
            content.add_widget(Label(
                text="Free Play — No Prizes\nPlay for Prizes to earn real rewards!",
                font_size="18sp", color=(0.55, 0.50, 0.60, 1),
                size_hint=(1, None), height=44, halign="center", valign="top",
            ))

        # Spacer
        content.add_widget(Widget(size_hint=(1, 1)))

        # Buttons
        btn_row = BoxLayout(orientation="horizontal", size_hint=(1, None),
                            height=cfg["button_height"], spacing=8)

        if self._paid_mode:
            currency = get_currency()
            again_text = f"Play Again ({PAID_ENTRY_COST})" if currency >= PAID_ENTRY_COST else "Not Enough Currency"
            again_btn = Button(
                text=again_text, font_size=cfg["button_font_size"],
                background_normal="",
                background_color=(0.28, 0.52, 0.28, 0.90) if currency >= PAID_ENTRY_COST else (0.25, 0.25, 0.25, 0.50),
                color=(1, 1, 1, 1),
            )
            if currency >= PAID_ENTRY_COST:
                again_btn.bind(on_release=self._play_again)
        else:
            again_btn = Button(
                text="Play Again (Free)", font_size=cfg["button_font_size"],
                background_normal="", background_color=(0.28, 0.52, 0.28, 0.90),
                color=(1, 1, 1, 1),
            )
            again_btn.bind(on_release=self._play_again)

            # "Play for Prizes" button in free mode
            paid_switch_btn = Button(
                text=f"Play for Prizes ({PAID_ENTRY_COST})",
                font_size=cfg["button_font_size"],
                background_normal="",
                background_color=(0.35, 0.25, 0.55, 0.90),
                color=(1, 1, 1, 1),
            )
            paid_switch_btn.bind(on_release=self._switch_to_paid)

        back_btn = Button(
            text="Back to Store", font_size=cfg["button_font_size"],
            background_normal="", background_color=(0.35, 0.30, 0.38, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )
        back_btn.bind(on_release=lambda _: self._go_to_store())

        btn_row.add_widget(again_btn)
        if not self._paid_mode:
            btn_row.add_widget(paid_switch_btn)
        btn_row.add_widget(back_btn)
        content.add_widget(btn_row)

        popup = Popup(title="", content=content, size_hint=cfg["size_hint"],
                      background_color=cfg["bg_color"], auto_dismiss=False)
        popup.open()
        self._results_popup = popup

    def _play_again(self, *args):
        if self._results_popup:
            self._results_popup.dismiss()
            self._results_popup = None
        self._cleanup()
        self._selected_heroines = []
        self._game = None
        self._show_arrival_modal()

    def _switch_to_paid(self, *args):
        """Switch from free mode to paid mode for the next game."""
        self._paid_mode = True
        if self._results_popup:
            self._results_popup.dismiss()
            self._results_popup = None
        self._cleanup()
        self._selected_heroines = []
        self._game = None
        self._show_arrival_modal()

    def _show_pause_menu(self):
        """Pause the game and show a popup with Resume / Quit options."""
        self._paused = True
        content = BoxLayout(orientation="vertical", padding=24, spacing=14)
        content.add_widget(Label(
            text="Game Paused",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="28sp", color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=44, halign="center", valign="middle",
        ))
        content.add_widget(Label(
            text=f"Wave: {self._game.current_wave if self._game else '?'}",
            font_size="18sp", color=(0.82, 0.78, 0.72, 1),
            size_hint=(1, None), height=28, halign="center", valign="middle",
        ))

        resume_btn = Button(
            text="Resume (Esc)", font_size="18sp",
            background_normal="", background_color=(0.28, 0.52, 0.28, 0.90),
            color=(1, 1, 1, 1), size_hint=(1, None), height=44,
        )
        resume_btn.bind(on_release=lambda _: self._resume_game())
        content.add_widget(resume_btn)

        quit_btn = Button(
            text="Quit to Store", font_size="18sp",
            background_normal="", background_color=(0.60, 0.28, 0.28, 0.90),
            color=(1, 1, 1, 1), size_hint=(1, None), height=44,
        )
        quit_btn.bind(on_release=lambda _: self._quit_to_store())
        content.add_widget(quit_btn)

        self._pause_popup = Popup(
            title="", content=content,
            size_hint=(0.45, 0.35),
            background_color=(0.06, 0.05, 0.14, 0.97),
            auto_dismiss=False,
        )
        self._pause_popup.open()

    def _resume_game(self, *args):
        """Resume the paused game."""
        self._paused = False
        if hasattr(self, "_pause_popup") and self._pause_popup:
            try:
                self._pause_popup.dismiss()
            except Exception:
                pass
            self._pause_popup = None

    def _quit_to_store(self):
        """Quit the current game and return to store without rewards."""
        self._paused = False
        if hasattr(self, "_pause_popup") and self._pause_popup:
            try:
                self._pause_popup.dismiss()
            except Exception:
                pass
            self._pause_popup = None
        self._cleanup()
        self._selected_heroines = []
        self._game = None
        if self.manager:
            self.manager.current = "store"

    def _go_to_store(self):
        # Dismiss the heroine selection popup before leaving
        if hasattr(self, "_selection_popup") and self._selection_popup:
            try:
                self._selection_popup.dismiss()
            except Exception:
                pass
            self._selection_popup = None
        if hasattr(self, "_results_popup") and self._results_popup:
            self._results_popup.dismiss()
            self._results_popup = None
        self._cleanup()
        if self.manager:
            self.manager.current = "store"

    def _show_message(self, title, message, on_dismiss=None):
        content = BoxLayout(orientation="vertical", padding=15, spacing=10)
        content.add_widget(Label(text=message, halign="center", valign="middle"))
        close_btn = Button(text="OK", size_hint_y=0.3)
        popup = Popup(title=title, content=content, size_hint=(0.45, 0.28),
                      background_color=(0.08, 0.06, 0.16, 0.97))
        close_btn.bind(on_release=popup.dismiss)
        content.add_widget(close_btn)
        if on_dismiss:
            popup.bind(on_dismiss=lambda _: on_dismiss())
        popup.open()
