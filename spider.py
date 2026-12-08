#!/usr/bin/env python3
from __future__ import annotations

import math
import random
import signal
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple


FPS = 36
CELL_W = 5.5
CELL_H = 8.5
FONT_SIZE = 8.5

ENABLE_AUTOSTART = False

CEPHALO_RADIUS = 13.5
ABDOMEN_OFFSET = 19.0
ABDOMEN_RX = 18.5
ABDOMEN_RY = 15.0

FEMUR_LEN = 38.0
TIBIA_LEN = 46.0
TARSUS_LEN = 32.0

BASE_SPEED = 160.0
MAX_SPEED = 310.0
STEP_TRIGGER_DIST = 34.0
STEP_DURATION = 0.12
STEP_HEIGHT = 20.0

CORE_CHARS = ("@", "#", "%", "W", "M", "B", "8", "&")
MID_CHARS = ("*", "+", "=", "x", "v", "o", ":")
FUZZ_CHARS = (".", ",", ":", ";", "-", "~", "'", "`")

WALK_DURATION_RANGE = (7.0, 12.0)
EVAPORATE_DURATION = 1.9
REFORM_DURATION = 1.1

EYE_MAIN_COLOR = "#ff1e1e"
EYE_SEC_COLOR = "#b81414"
SHADOW_COLOR = "#0a0a0a"


ANIMATIONS_50: Tuple[str, ...] = (
    "prowl_steady",
    "skitter_dash",
    "predator_stalk",
    "ambush_freeze",
    "leg_wave_front",
    "leg_tap_strike",
    "palp_wiggle",
    "abdomen_sway",
    "circle_strafe_l",
    "circle_strafe_r",
    "zigzag_scurry",
    "backpedal_caution",
    "threat_rearing",
    "shiver_nervous",
    "spin_pirouette",
    "figure_eight",
    "pounce_lunge",
    "side_hop_l",
    "side_hop_r",
    "high_step_march",
    "low_crawl_stealth",
    "head_tilt_curious",
    "leg_stretch_rear",
    "leg_rub_clean",
    "tremor_charge",
    "arc_sweep",
    "stutter_step",
    "orbit_point",
    "hover_jitter",
    "snare_twitch",
    "eye_pulse_flare",
    "setae_ruffle",
    "tarsus_drumroll",
    "crab_walk_l",
    "crab_walk_r",
    "sprint_burst",
    "creep_slow",
    "pivot_scan",
    "wave_ripple",
    "hop_and_land",
    "swirl_weave",
    "guard_stance",
    "dart_retreat",
    "pulse_stride",
    "glitch_flicker",
    "smoke_evaporate",
    "ash_dissolve",
    "ember_drift",
    "sudden_reappear",
    "teleport_strike",
)


def clamp(val: float, lo: float, hi: float) -> float:
    return lo if val < lo else (hi if val > hi else val)


def normalize_angle(angle: float) -> float:
    while angle > math.pi:
        angle -= 2.0 * math.pi
    while angle < -math.pi:
        angle += 2.0 * math.pi
    return angle


def solve_two_bone_ik(
    root_x: float,
    root_y: float,
    target_x: float,
    target_y: float,
    len1: float,
    len2: float,
    bend_dir: float,
) -> Tuple[float, float, float, float]:
    dx = target_x - root_x
    dy = target_y - root_y
    dist = math.hypot(dx, dy)
    if dist < 1e-4:
        dist = 1e-4

    max_reach = (len1 + len2) * 0.995
    min_reach = abs(len1 - len2) + 1.0
    clamped = clamp(dist, min_reach, max_reach)

    base_angle = math.atan2(dy, dx)
    cos_a = clamp(
        (len1 * len1 + clamped * clamped - len2 * len2) / (2.0 * len1 * clamped),
        -1.0,
        1.0,
    )
    angle_a = math.acos(cos_a)

    joint_angle = base_angle + bend_dir * angle_a
    jx = root_x + math.cos(joint_angle) * len1
    jy = root_y + math.sin(joint_angle) * len1

    end_x = root_x + (dx / dist) * clamped
    end_y = root_y + (dy / dist) * clamped
    return jx, jy, end_x, end_y


def setup_autostart_if_enabled() -> None:
    if not ENABLE_AUTOSTART:
        return
    script_path = str(Path(__file__).resolve())
    python_exe = sys.executable

    if sys.platform == "darwin":
        plist_dir = Path.home() / "Library" / "LaunchAgents"
        plist_dir.mkdir(parents=True, exist_ok=True)
        plist_path = plist_dir / "com.local.spider.overlay.plist"
        plist_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.local.spider.overlay</string>
    <key>ProgramArguments</key>
    <array>
        <string>{python_exe}</string>
        <string>{script_path}</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
</dict>
</plist>
"""
        plist_path.write_text(plist_xml, encoding="utf-8")
    elif sys.platform.startswith("win"):
        try:
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_SET_VALUE,
            )
            with key:
                winreg.SetValueEx(
                    key,
                    "AsciiSpiderOverlay",
                    0,
                    winreg.REG_SZ,
                    f'"{python_exe}" "{script_path}"',
                )
        except Exception:
            pass


class SpiderLeg:
    def __init__(
        self,
        index: int,
        side: int,
        mount_angle: float,
        rest_dist: float,
        gait_group: int,
        scale: float = 1.0,
    ) -> None:
        self.index = index
        self.side = side
        self.mount_angle = mount_angle
        self.rest_dist = rest_dist
        self.gait_group = gait_group
        self.scale = scale

        self.foot_x = 0.0
        self.foot_y = 0.0
        self.step_start_x = 0.0
        self.step_start_y = 0.0
        self.step_target_x = 0.0
        self.step_target_y = 0.0
        self.stepping = False
        self.step_progress = 0.0
        self.seed = index * 137 + 29

    def ideal_foot_pos(self, cx: float, cy: float, heading: float) -> Tuple[float, float]:
        world_angle = heading + self.mount_angle
        return (
            cx + math.cos(world_angle) * self.rest_dist,
            cy + math.sin(world_angle) * self.rest_dist,
        )

    def reset_to_body(self, cx: float, cy: float, heading: float) -> None:
        ix, iy = self.ideal_foot_pos(cx, cy, heading)
        self.foot_x = ix
        self.foot_y = iy
        self.stepping = False
        self.step_progress = 0.0

    def start_step(self, target_x: float, target_y: float) -> None:
        self.stepping = True
        self.step_progress = 0.0
        self.step_start_x = self.foot_x
        self.step_start_y = self.foot_y
        self.step_target_x = target_x
        self.step_target_y = target_y

    def update(self, dt: float, step_dur: float = STEP_DURATION) -> None:
        if not self.stepping:
            return
        self.step_progress += dt / max(0.03, step_dur)
        if self.step_progress >= 1.0:
            self.foot_x = self.step_target_x
            self.foot_y = self.step_target_y
            self.stepping = False
            self.step_progress = 0.0
        else:
            t = self.step_progress
            smooth = t * t * (3.0 - 2.0 * t)
            self.foot_x = self.step_start_x + (self.step_target_x - self.step_start_x) * smooth
            self.foot_y = self.step_start_y + (self.step_target_y - self.step_start_y) * smooth

    def get_joints(
        self,
        cx: float,
        cy: float,
        heading: float,
        y_up: bool = True,
        anim_name: str = "prowl_steady",
        anim_t: float = 0.0,
        mood: str = "normal",
    ) -> Tuple[
        Tuple[float, float],
        Tuple[float, float],
        Tuple[float, float],
        Tuple[float, float],
        float,
    ]:
        shoulder_angle = heading + self.mount_angle * 0.72
        sx = cx + math.cos(shoulder_angle) * (CEPHALO_RADIUS * 0.85)
        sy = cy + math.sin(shoulder_angle) * (CEPHALO_RADIUS * 0.85)

        fx, fy = self.foot_x, self.foot_y
        lift = 0.0
        if self.stepping:
            lift = math.sin(self.step_progress * math.pi)
            h_mul = 1.65 if anim_name == "high_step_march" else (1.35 if mood == "angry" else 1.0)
            arc = lift * STEP_HEIGHT * h_mul
            fy += (arc * 0.75) if y_up else (-arc * 0.75)
            fx += math.cos(heading + self.mount_angle) * arc * 0.28

        if self.index in (0, 1):
            if anim_name == "leg_wave_front":
                wave = 0.5 + 0.5 * math.sin(anim_t * 11.0 + self.index * 1.4)
                lift = max(lift, wave)
                fx += math.cos(heading + self.side * 0.4) * (wave * 24.0)
                fy += (wave * 26.0) if y_up else (-wave * 26.0)
            elif anim_name in ("leg_tap_strike", "threat_rearing"):
                tap = abs(math.sin(anim_t * (15.0 if mood == "angry" else 9.0) + self.index * 0.8))
                lift = max(lift, tap)
                fx += math.cos(heading) * (tap * (38.0 if mood == "angry" else 30.0))
                fy += (tap * 22.0) if y_up else (-tap * 22.0)
            elif anim_name == "tarsus_drumroll":
                drum = abs(math.sin(anim_t * 20.0 + self.index))
                lift = max(lift, drum * 0.7)
                fy += (drum * 12.0) if y_up else (-drum * 12.0)

        dx = fx - sx
        dy = fy - sy
        leg_dir = math.atan2(dy, dx)
        bend = -self.side

        femur_len = FEMUR_LEN * self.scale
        tibia_len = TIBIA_LEN * self.scale
        tarsus_len = TARSUS_LEN * self.scale

        femur_lift = 0.44 * bend
        kx = sx + math.cos(leg_dir + femur_lift) * femur_len
        ky = sy + math.sin(leg_dir + femur_lift) * femur_len + (9.0 if y_up else -9.0)

        ax, ay, ex, ey = solve_two_bone_ik(
            kx, ky, fx, fy, tibia_len, tarsus_len, bend_dir=-bend
        )
        return (sx, sy), (kx, ky), (ax, ay), (ex, ey), lift


class Particle:
    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        ch: str,
        color: str,
        alpha: float,
        max_life: float,
        target_x: float = 0.0,
        target_y: float = 0.0,
        is_eye: bool = False,
    ) -> None:
        self.x = x
        self.y = y
        self.start_x = x
        self.start_y = y
        self.vx = vx
        self.vy = vy
        self.ch = ch
        self.color = color
        self.alpha = alpha
        self.life = 0.0
        self.max_life = max_life
        self.target_x = target_x
        self.target_y = target_y
        self.is_eye = is_eye


class DetailedProceduralSpider:
    def __init__(
        self,
        screen_w: float,
        screen_h: float,
        y_up: bool = True,
    ) -> None:
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.y_up = y_up

        self.x = screen_w * 0.5
        self.y = screen_h * 0.5
        self.pointer_x: Optional[float] = None
        self.pointer_y: Optional[float] = None
        self.last_pointer_x: Optional[float] = None
        self.last_pointer_y: Optional[float] = None
        self.pointer_idle_time = 0.0

        self.mood = "normal"
        self.mood_timer = 3.5

        self.heading = random.uniform(-math.pi, math.pi)
        self.speed = BASE_SPEED
        self.target_heading = self.heading
        self.vx = 0.0
        self.vy = 0.0

        self.time = 0.0
        self.anim_index = 0
        self.current_anim = ANIMATIONS_50[0]
        self.anim_timer = 2.2
        self.anim_elapsed = 0.0

        self.wander_timer = 0.0
        self.scurry_timer = random.uniform(1.0, 2.5)
        self.active_gait_group = 0

        self.phase = "walking"
        self.phase_timer = random.uniform(*WALK_DURATION_RANGE)
        self.particles: List[Particle] = []
        self.trail_particles: List[Particle] = []

        angles_deg = (30.0, 64.0, 106.0, 146.0)
        rest_dists = (94.0, 86.0, 84.0, 98.0)
        scales = (1.08, 0.96, 0.95, 1.12)

        self.legs: List[SpiderLeg] = []
        idx = 0
        for pair_i, (ang_deg, rdist, sc) in enumerate(zip(angles_deg, rest_dists, scales)):
            ang_rad = math.radians(ang_deg)
            for side in (-1, 1):
                group = (pair_i + (0 if side == -1 else 1)) % 2
                self.legs.append(SpiderLeg(idx, side, side * ang_rad, rdist, group, scale=sc))
                idx += 1

        for leg in self.legs:
            leg.reset_to_body(self.x, self.y, self.heading)

    def set_pointer_pos(self, px: float, py: float) -> None:
        clamped_x = clamp(px, 0.0, max(1.0, self.screen_w))
        clamped_y = clamp(py, 0.0, max(1.0, self.screen_h))
        if self.last_pointer_x is not None and self.last_pointer_y is not None:
            moved = math.hypot(clamped_x - self.last_pointer_x, clamped_y - self.last_pointer_y)
            if moved > 4.0:
                self.pointer_idle_time = 0.0
                if moved > 42.0 and self.mood != "angry" and self.phase == "walking":
                    self.mood = "angry"
                    self.mood_timer = random.uniform(2.6, 4.5)
                    self.set_animation("pounce_lunge", duration=1.6)
        self.last_pointer_x = clamped_x
        self.last_pointer_y = clamped_y
        self.pointer_x = clamped_x
        self.pointer_y = clamped_y

    def set_animation(self, name: str, duration: float = 2.2) -> None:
        if name in ANIMATIONS_50:
            self.current_anim = name
            self.anim_index = ANIMATIONS_50.index(name)
        self.anim_timer = duration
        self.anim_elapsed = 0.0

    def next_animation(self) -> None:
        if self.mood == "angry":
            angry_pool = ("pounce_lunge", "skitter_dash", "sprint_burst", "leg_tap_strike", "tremor_charge")
            self.set_animation(random.choice(angry_pool), duration=random.uniform(1.2, 2.2))
            return
        if self.mood == "bored":
            bored_pool = ("creep_slow", "smoke_evaporate", "ash_dissolve", "abdomen_sway", "ambush_freeze")
            self.set_animation(random.choice(bored_pool), duration=random.uniform(1.4, 2.4))
            return

        self.anim_index = (self.anim_index + 1) % len(ANIMATIONS_50)
        self.current_anim = ANIMATIONS_50[self.anim_index]
        self.anim_timer = random.uniform(1.5, 2.8)
        self.anim_elapsed = 0.0

    def start_evaporation(self) -> None:
        if self.phase != "evaporating":
            self._spawn_evaporation()
            self.phase = "evaporating"
            self.phase_timer = EVAPORATE_DURATION

    def trigger_sudden_reappear(self, new_x: Optional[float] = None, new_y: Optional[float] = None) -> None:
        if new_x is not None and new_y is not None:
            tx, ty = new_x, new_y
        elif self.pointer_x is not None and self.pointer_y is not None:
            ang = random.uniform(-math.pi, math.pi)
            dist = random.uniform(60.0, 140.0)
            tx = self.pointer_x + math.cos(ang) * dist
            ty = self.pointer_y + math.sin(ang) * dist
        else:
            tx = random.uniform(120.0, max(130.0, self.screen_w - 120.0))
            ty = random.uniform(120.0, max(130.0, self.screen_h - 120.0))

        self.x = clamp(tx, 50.0, max(50.0, self.screen_w - 50.0))
        self.y = clamp(ty, 50.0, max(50.0, self.screen_h - 50.0))
        if self.pointer_x is not None and self.pointer_y is not None:
            self.heading = math.atan2(self.pointer_y - self.y, self.pointer_x - self.x)
        else:
            self.heading = random.uniform(-math.pi, math.pi)
        self.target_heading = self.heading
        for leg in self.legs:
            leg.reset_to_body(self.x, self.y, self.heading)
        self.phase = "walking"
        self.phase_timer = random.uniform(*WALK_DURATION_RANGE)
        self.pointer_idle_time = 0.0
        self.set_animation("sudden_reappear", duration=0.9)

    def _spawn_evaporation(self) -> None:
        current_grid = self._rasterize_spider_body()
        self.particles = []
        up_sign = 1.0 if self.y_up else -1.0
        for (gx, gy), (ch, color, alpha, prio) in current_grid.items():
            if prio == 0:
                continue
            px = gx * CELL_W
            py = gy * CELL_H
            dx = px - self.x
            dy = py - self.y
            ang = math.atan2(dy, dx) + random.uniform(-0.85, 0.85)
            spd = random.uniform(28.0, 115.0)
            vx = math.cos(ang) * spd + random.uniform(-22.0, 22.0)
            vy = math.sin(ang) * spd + up_sign * random.uniform(35.0, 110.0)
            life = random.uniform(EVAPORATE_DURATION * 0.5, EVAPORATE_DURATION)
            ev_ch = random.choice(("~", ".", ",", ":", "*", "+", "`", " "))
            self.particles.append(
                Particle(
                    px,
                    py,
                    vx,
                    vy,
                    ev_ch if prio != 10 else ch,
                    color,
                    alpha,
                    life,
                    is_eye=(prio == 10),
                )
            )

    def _update_mood(self, dt: float) -> None:
        self.pointer_idle_time += dt
        if self.pointer_idle_time > 5.0 and self.mood != "angry":
            self.mood = "bored"

        self.mood_timer -= dt
        if self.mood_timer <= 0.0:
            if self.mood == "angry":
                self.mood = "normal"
                self.mood_timer = random.uniform(3.5, 6.0)
            elif self.mood == "bored" and self.phase == "walking":
                self.start_evaporation()
                self.mood = "normal"
                self.mood_timer = random.uniform(3.5, 6.0)
            else:
                roll = random.random()
                if roll < 0.28:
                    self.mood = "angry"
                    self.mood_timer = random.uniform(2.5, 4.2)
                    self.set_animation("sprint_burst", duration=1.5)
                elif roll < 0.56:
                    self.mood = "bored"
                    self.mood_timer = random.uniform(2.0, 3.5)
                else:
                    self.mood = "normal"
                    self.mood_timer = random.uniform(3.0, 5.5)

    def update(self, dt: float) -> None:
        self.time += dt
        self.anim_timer -= dt
        self.anim_elapsed += dt
        self._update_mood(dt)

        if self.anim_timer <= 0.0:
            self.next_animation()

        up_sign = 1.0 if self.y_up else -1.0
        alive_trail: List[Particle] = []
        for p in self.trail_particles:
            p.life += dt
            if p.life < p.max_life:
                p.x += p.vx * dt
                p.y += p.vy * dt
                p.vy += up_sign * 14.0 * dt
                alive_trail.append(p)
        self.trail_particles = alive_trail

        if self.phase == "evaporating":
            self.phase_timer -= dt
            for p in self.particles:
                p.life += dt
                p.x += p.vx * dt
                p.y += p.vy * dt
                p.vx *= 0.96
                p.vy = p.vy * 0.96 + up_sign * 26.0 * dt
            if self.phase_timer <= 0.0:
                self.trigger_sudden_reappear()
            return

        self.phase_timer -= dt
        if self.phase_timer <= 0.0:
            self.start_evaporation()
            return

        self.wander_timer -= dt
        self.scurry_timer -= dt

        speed_mul = 1.0
        turn_rate = 4.6
        if self.mood == "angry":
            speed_mul = 1.85
            turn_rate = 7.0
        elif self.mood == "bored":
            speed_mul = 0.45
            turn_rate = 2.5

        if self.current_anim in ("skitter_dash", "pounce_lunge", "sprint_burst", "dart_retreat"):
            speed_mul *= 1.45
            turn_rate = 6.8
        elif self.current_anim in ("predator_stalk", "creep_slow", "low_crawl_stealth"):
            speed_mul *= 0.65
        elif self.current_anim in ("ambush_freeze", "guard_stance", "leg_wave_front"):
            speed_mul *= 0.15
        elif self.current_anim == "leg_tap_strike":
            speed_mul *= 0.4
        elif self.current_anim in ("spin_pirouette", "pivot_scan"):
            speed_mul *= 0.25
            self.target_heading = normalize_angle(self.heading + 6.5 * dt)
        elif self.current_anim in ("circle_strafe_l", "orbit_point"):
            self.target_heading = normalize_angle(self.heading + 2.4 * dt)
        elif self.current_anim == "circle_strafe_r":
            self.target_heading = normalize_angle(self.heading - 2.4 * dt)
        elif self.current_anim == "zigzag_scurry":
            if self.wander_timer <= 0.0:
                self.wander_timer = 0.25
                sign = 1.0 if (int(self.time * 4) % 2 == 0) else -1.0
                self.target_heading = normalize_angle(self.heading + sign * 1.15)
        elif self.current_anim == "backpedal_caution":
            speed_mul *= -0.65

        if self.pointer_x is not None and self.pointer_y is not None:
            dx = self.pointer_x - self.x
            dy = self.pointer_y - self.y
            dist = math.hypot(dx, dy)
            if dist > 28.0:
                self.target_heading = math.atan2(dy, dx)
                top_spd = MAX_SPEED * (1.35 if self.mood == "angry" else 1.0)
                self.speed = clamp(dist * (1.85 if self.mood == "angry" else 1.35), BASE_SPEED, top_spd)
            else:
                self.speed = BASE_SPEED * (0.9 if self.mood == "angry" else 0.45)
                if self.current_anim != "leg_tap_strike":
                    self.set_animation("leg_tap_strike", duration=0.8)
        else:
            if self.wander_timer <= 0.0:
                self.wander_timer = random.uniform(0.5, 1.5)
                self.target_heading = normalize_angle(self.heading + random.uniform(-1.35, 1.35))
            if self.scurry_timer <= 0.0:
                self.scurry_timer = random.uniform(1.1, 2.6)
                self.speed = random.choice([BASE_SPEED * 0.75, BASE_SPEED, MAX_SPEED])

        diff = normalize_angle(self.target_heading - self.heading)
        self.heading = normalize_angle(self.heading + clamp(diff, -turn_rate * dt, turn_rate * dt))

        pulse = 1.0 + 0.12 * math.sin(self.time * (14.0 if self.mood == "angry" else 8.0))
        cur_speed = self.speed * speed_mul * pulse
        self.vx = math.cos(self.heading) * cur_speed
        self.vy = math.sin(self.heading) * cur_speed

        self.x = clamp(self.x + self.vx * dt, 40.0, max(40.0, self.screen_w - 40.0))
        self.y = clamp(self.y + self.vy * dt, 40.0, max(40.0, self.screen_h - 40.0))

        if abs(cur_speed) > 25.0 and random.random() < 0.45 and len(self.trail_particles) < 60:
            ox = self.x + random.uniform(-22.0, 22.0)
            oy = self.y + random.uniform(-22.0, 22.0)
            trail_col = "#ff4d4d" if self.mood == "angry" else "#666666"
            self.trail_particles.append(
                Particle(
                    ox,
                    oy,
                    random.uniform(-12.0, 12.0),
                    up_sign * random.uniform(10.0, 28.0),
                    random.choice((".", ",", "~", "`")),
                    trail_col,
                    0.55,
                    random.uniform(0.35, 0.75),
                )
            )

        step_dur = 0.065 if self.mood == "angry" else (0.08 if self.current_anim in ("skitter_dash", "sprint_burst") else STEP_DURATION)
        for leg in self.legs:
            leg.update(dt, step_dur=step_dur)

        any_stepping_in_other = any(
            leg.stepping and leg.gait_group != self.active_gait_group for leg in self.legs
        )
        if not any_stepping_in_other:
            triggered = False
            for leg in self.legs:
                if leg.gait_group != self.active_gait_group or leg.stepping:
                    continue
                ix, iy = leg.ideal_foot_pos(self.x, self.y, self.heading)
                dist = math.hypot(ix - leg.foot_x, iy - leg.foot_y)
                if dist > STEP_TRIGGER_DIST:
                    lead_x = ix + self.vx * (step_dur * 0.68)
                    lead_y = iy + self.vy * (step_dur * 0.68)
                    leg.start_step(lead_x, lead_y)
                    triggered = True
            if triggered:
                self.active_gait_group = 1 - self.active_gait_group

    def rasterize_ascii(self) -> Dict[Tuple[int, int], Tuple[str, str, float, int]]:
        if self.phase == "evaporating":
            grid: Dict[Tuple[int, int], Tuple[str, str, float, int]] = {}
            for p in self.particles:
                ratio = clamp(p.life / max(p.max_life, 1e-4), 0.0, 1.0)
                if ratio >= 1.0:
                    continue
                gx = int(round(p.x / CELL_W))
                gy = int(round(p.y / CELL_H))
                alpha = p.alpha * ((1.0 - ratio) ** 1.4)
                ch = random.choice(FUZZ_CHARS) if ratio > 0.35 and not p.is_eye else p.ch
                col = "#ff4545" if (self.mood == "angry" and not p.is_eye) else ("#9e9e9e" if not p.is_eye else EYE_MAIN_COLOR)
                grid[(gx, gy)] = (ch, col, alpha, 10 if p.is_eye else 2)
            return grid

        grid = self._rasterize_spider_body()

        if self.current_anim == "glitch_flicker" and int(self.time * 24) % 3 == 0:
            shifted: Dict[Tuple[int, int], Tuple[str, str, float, int]] = {}
            dx_cell = random.choice((-2, -1, 1, 2))
            for (gx, gy), val in grid.items():
                shifted[(gx + dx_cell, gy)] = (
                    val[0],
                    "#ff6b6b" if self.mood == "angry" else ("#d8b4fe" if val[3] < 10 else val[1]),
                    val[2] * 0.85,
                    val[3],
                )
            grid = shifted

        for p in self.trail_particles:
            ratio = clamp(p.life / max(p.max_life, 1e-4), 0.0, 1.0)
            gx = int(round(p.x / CELL_W))
            gy = int(round(p.y / CELL_H))
            if (gx, gy) not in grid:
                grid[(gx, gy)] = (p.ch, p.color, p.alpha * (1.0 - ratio), 1)
        return grid

    def _rasterize_spider_body(self) -> Dict[Tuple[int, int], Tuple[str, str, float, int]]:
        grid: Dict[Tuple[int, int], Tuple[str, str, float, int]] = {}
        tick = int(self.time * (24.0 if self.mood == "angry" else 16.0))
        fwd_x = math.cos(self.heading)
        fwd_y = math.sin(self.heading)
        right_x = -fwd_y
        right_y = fwd_x

        is_angry = self.mood == "angry"
        leg_hi = "#ff4a4a" if is_angry else "#dedede"
        leg_mid = "#d92b2b" if is_angry else "#c6c6c6"
        leg_lo = "#a81c1c" if is_angry else "#a6a6a6"
        joint_col = "#ff8585" if is_angry else "#efefef"
        claw_col = "#ff5c5c" if is_angry else "#d0d0d0"
        ceph_hi = "#ff5252" if is_angry else "#e6e6e6"
        ceph_mid = "#cf2929" if is_angry else "#c8c8c8"
        ceph_lo = "#961919" if is_angry else "#949494"

        def put_cell(gx: int, gy: int, ch: str, color: str, alpha: float, priority: int) -> None:
            existing = grid.get((gx, gy))
            if existing is None or priority >= existing[3]:
                grid[(gx, gy)] = (ch, color, alpha, priority)

        def draw_segment(
            p0: Tuple[float, float],
            p1: Tuple[float, float],
            seed: int,
            thickness: float,
            base_color: str,
            shadow_offset: Tuple[float, float],
            prio: int = 3,
        ) -> None:
            x0, y0 = p0
            x1, y1 = p1
            dx = x1 - x0
            dy = y1 - y0
            length = math.hypot(dx, dy)
            steps = max(3, int(length / (CELL_W * 0.55)))
            sox, soy = shadow_offset

            for i in range(steps + 1):
                t = i / steps
                px = x0 + dx * t
                py = y0 + dy * t

                sgx = int(round((px + sox) / CELL_W))
                sgy = int(round((py + soy) / CELL_H))
                put_cell(sgx, sgy, ".", SHADOW_COLOR, 0.30, priority=0)

                gx = int(round(px / CELL_W))
                gy = int(round(py / CELL_H))

                palette = CORE_CHARS if thickness > 1.15 else MID_CHARS
                ch = palette[(i + seed + (tick // 4)) % len(palette)]
                put_cell(gx, gy, ch, base_color, 0.96, priority=prio)

                if thickness >= 0.95 and (i % 2 == 0):
                    h = (seed * 37 + i * 19 + (tick // 2)) & 0xFFFF
                    ox = (h % 3) - 1
                    oy = ((h >> 3) % 3) - 1
                    if ox != 0 or oy != 0:
                        fch = FUZZ_CHARS[h % len(FUZZ_CHARS)]
                        put_cell(gx + ox, gy + oy, fch, "#b82525" if is_angry else "#7d7d7d", 0.78, priority=prio - 1)

        palp_wiggle = math.sin(self.time * (22.0 if self.current_anim == "palp_wiggle" else 12.0)) * 0.25
        for side in (-1, 1):
            p_ang = self.heading + side * (0.36 + palp_wiggle * side)
            p_base = (
                self.x + fwd_x * (CEPHALO_RADIUS * 0.75) + right_x * (side * 4.5),
                self.y + fwd_y * (CEPHALO_RADIUS * 0.75) + right_y * (side * 4.5),
            )
            p_mid = (
                p_base[0] + math.cos(p_ang) * 12.0,
                p_base[1] + math.sin(p_ang) * 12.0,
            )
            p_tip = (
                p_mid[0] + math.cos(p_ang - side * 0.45) * 10.0,
                p_mid[1] + math.sin(p_ang - side * 0.45) * 10.0,
            )
            draw_segment(p_base, p_mid, 90 + side, 0.9, leg_mid, (4.0, -5.0), prio=4)
            draw_segment(p_mid, p_tip, 95 + side, 0.75, leg_lo, (3.0, -4.0), prio=4)

        sh_sign = -1.0 if self.y_up else 1.0
        for leg in self.legs:
            s, k, a, f, lift = leg.get_joints(
                self.x,
                self.y,
                self.heading,
                y_up=self.y_up,
                anim_name=self.current_anim,
                anim_t=self.anim_elapsed,
                mood=self.mood,
            )
            sh_dist = 6.0 + lift * 14.0
            sh_off = (sh_dist * 0.65, sh_sign * sh_dist)

            draw_segment(s, k, leg.seed + 1, thickness=1.35, base_color=leg_hi, shadow_offset=sh_off, prio=3)
            draw_segment(k, a, leg.seed + 7, thickness=1.10, base_color=leg_mid, shadow_offset=sh_off, prio=3)
            draw_segment(a, f, leg.seed + 13, thickness=0.80, base_color=leg_lo, shadow_offset=sh_off, prio=3)

            for jx, jy in (k, a):
                put_cell(int(round(jx / CELL_W)), int(round(jy / CELL_H)), "@", joint_col, 1.0, priority=4)
            put_cell(int(round(f[0] / CELL_W)), int(round(f[1] / CELL_H)), "*", claw_col, 0.95, priority=4)

        sway = math.sin(self.time * 9.0) * 3.5 if self.current_anim == "abdomen_sway" else 0.0
        ab_x = self.x - fwd_x * ABDOMEN_OFFSET + right_x * sway
        ab_y = self.y - fwd_y * ABDOMEN_OFFSET + right_y * sway
        self._draw_abdomen(ab_x, ab_y, tick, put_cell, is_angry)
        self._draw_cephalothorax(self.x, self.y, tick, put_cell, ceph_hi, ceph_mid, ceph_lo)

        eye_flare = 1.0 + 0.35 * math.sin(self.time * 12.0) if (self.current_anim == "eye_pulse_flare" or is_angry) else 1.0
        for side in (-1, 1):
            ex = self.x + fwd_x * (CEPHALO_RADIUS * 0.82) + right_x * (side * 3.8)
            ey = self.y + fwd_y * (CEPHALO_RADIUS * 0.82) + right_y * (side * 3.8)
            egx = int(round(ex / CELL_W))
            egy = int(round(ey / CELL_H))
            put_cell(egx, egy, "@", EYE_MAIN_COLOR, clamp(eye_flare, 0.4, 1.0), priority=10)
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                put_cell(egx + ox, egy + oy, "+", EYE_SEC_COLOR, 0.55 if is_angry else 0.45, priority=7)

        sec_offsets = ((0.68, -7.2), (0.68, 7.2), (0.38, -6.0), (0.38, 6.0))
        for fwd_mul, lat_off in sec_offsets:
            ex = self.x + fwd_x * (CEPHALO_RADIUS * fwd_mul) + right_x * lat_off
            ey = self.y + fwd_y * (CEPHALO_RADIUS * fwd_mul) + right_y * lat_off
            put_cell(int(round(ex / CELL_W)), int(round(ey / CELL_H)), "o", EYE_SEC_COLOR, 0.95, priority=9)

        return grid

    def _draw_abdomen(self, cx: float, cy: float, tick: int, put_cell, is_angry: bool) -> None:
        cos_h = math.cos(-self.heading)
        sin_h = math.sin(-self.heading)
        bound = max(ABDOMEN_RX, ABDOMEN_RY) + 8.0

        gx0 = int(math.floor((cx - bound) / CELL_W))
        gx1 = int(math.ceil((cx + bound) / CELL_W))
        gy0 = int(math.floor((cy - bound) / CELL_H))
        gy1 = int(math.ceil((cy + bound) / CELL_H))

        for gy in range(gy0, gy1 + 1):
            for gx in range(gx0, gx1 + 1):
                px = gx * CELL_W
                py = gy * CELL_H
                dx = px - cx
                dy = py - cy
                lx = dx * cos_h - dy * sin_h
                ly = dx * sin_h + dy * cos_h

                norm = math.hypot(lx / ABDOMEN_RX, ly / ABDOMEN_RY)
                if norm <= 1.0:
                    chevron = abs(abs(ly) - (lx + ABDOMEN_RX * 0.4) * 0.55) < 2.6
                    if norm < 0.45:
                        ch = "@" if chevron else CORE_CHARS[(gx + gy + tick // 5) % 4]
                        col = "#ff2424" if (chevron or is_angry) else "#dcdcdc"
                    elif norm < 0.82:
                        ch = "#" if chevron else CORE_CHARS[3 + ((gx * 2 + gy) % 4)]
                        col = "#cc1e1e" if (chevron or is_angry) else "#bebebe"
                    else:
                        ch = FUZZ_CHARS[(gx + gy * 2) % len(FUZZ_CHARS)]
                        col = "#9e1616" if is_angry else "#8c8c8c"
                    put_cell(gx, gy, ch, col, 0.97, priority=5)

    def _draw_cephalothorax(
        self,
        cx: float,
        cy: float,
        tick: int,
        put_cell,
        hi: str,
        mid: str,
        lo: str,
    ) -> None:
        r = CEPHALO_RADIUS
        gx0 = int(math.floor((cx - r - 4) / CELL_W))
        gx1 = int(math.ceil((cx + r + 4) / CELL_W))
        gy0 = int(math.floor((cy - r - 4) / CELL_H))
        gy1 = int(math.ceil((cy + r + 4) / CELL_H))

        for gy in range(gy0, gy1 + 1):
            for gx in range(gx0, gx1 + 1):
                px = gx * CELL_W
                py = gy * CELL_H
                dist = math.hypot(px - cx, py - cy)
                if dist <= r:
                    norm = dist / max(r, 1.0)
                    if norm < 0.52:
                        ch = CORE_CHARS[(gx + gy + tick // 4) % 3]
                        col = hi
                    elif norm < 0.85:
                        ch = MID_CHARS[(gx * 3 + gy) % 4]
                        col = mid
                    else:
                        ch = FUZZ_CHARS[(gx + gy) % len(FUZZ_CHARS)]
                        col = lo
                    put_cell(gx, gy, ch, col, 0.98, priority=6)


def run_macos() -> None:
    import objc
    from AppKit import (
        NSApplication,
        NSApplicationActivationPolicyAccessory,
        NSBackingStoreBuffered,
        NSBezierPath,
        NSColor,
        NSEvent,
        NSFont,
        NSFontAttributeName,
        NSForegroundColorAttributeName,
        NSScreen,
        NSScreenSaverWindowLevel,
        NSString,
        NSTimer,
        NSView,
        NSWindow,
        NSWindowCollectionBehaviorCanJoinAllSpaces,
        NSWindowCollectionBehaviorFullScreenAuxiliary,
        NSWindowCollectionBehaviorStationary,
        NSWindowStyleMaskBorderless,
    )
    from Foundation import NSMakeRect, NSObject

    class SpiderOverlayView(NSView):
        def initWithFrame_spider_(self, frame, spider: DetailedProceduralSpider):
            self = objc.super(SpiderOverlayView, self).initWithFrame_(frame)
            if self is None:
                return None
            self.spider = spider
            self.grid: Dict[Tuple[int, int], Tuple[str, str, float, int]] = {}
            self.font = NSFont.fontWithName_size_("Menlo-Bold", FONT_SIZE) or NSFont.monospacedSystemFontOfSize_weight_(FONT_SIZE, 0.4)
            self._color_cache: Dict[Tuple[str, float], NSColor] = {}
            return self

        def isOpaque(self) -> bool:
            return False

        def _get_ns_color(self, hex_color: str, alpha: float) -> NSColor:
            q_alpha = round(alpha, 2)
            key = (hex_color, q_alpha)
            col = self._color_cache.get(key)
            if col is None:
                h = hex_color.lstrip("#")
                r = int(h[0:2], 16) / 255.0
                g = int(h[2:4], 16) / 255.0
                b = int(h[4:6], 16) / 255.0
                col = NSColor.colorWithCalibratedRed_green_blue_alpha_(r, g, b, q_alpha)
                self._color_cache[key] = col
            return col

        def drawRect_(self, rect) -> None:
            NSColor.clearColor().set()
            NSBezierPath.fillRect_(rect)
            for (gx, gy), (ch, hex_col, alpha, _prio) in self.grid.items():
                if alpha <= 0.02:
                    continue
                attrs = {
                    NSFontAttributeName: self.font,
                    NSForegroundColorAttributeName: self._get_ns_color(hex_col, alpha),
                }
                NSString.stringWithString_(ch).drawAtPoint_withAttributes_(
                    (gx * CELL_W, gy * CELL_H), attrs
                )

    class OverlayController(NSObject):
        def initWithView_spider_origin_(
            self,
            view: SpiderOverlayView,
            spider: DetailedProceduralSpider,
            origin: Tuple[float, float],
        ):
            self = objc.super(OverlayController, self).init()
            if self is None:
                return None
            self.view = view
            self.spider = spider
            self.origin_x, self.origin_y = origin
            self.last_t = time.perf_counter()
            return self

        def tick_(self, _timer) -> None:
            now = time.perf_counter()
            dt = min(0.05, max(1e-4, now - self.last_t))
            self.last_t = now

            mouse_loc = NSEvent.mouseLocation()
            self.spider.set_pointer_pos(
                mouse_loc.x - self.origin_x,
                mouse_loc.y - self.origin_y,
            )
            self.spider.update(dt)
            self.view.grid = self.spider.rasterize_ascii()
            self.view.setNeedsDisplay_(True)

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)

    screens = NSScreen.screens()
    min_x = min(s.frame().origin.x for s in screens)
    min_y = min(s.frame().origin.y for s in screens)
    max_x = max(s.frame().origin.x + s.frame().size.width for s in screens)
    max_y = max(s.frame().origin.y + s.frame().size.height for s in screens)
    full_rect = NSMakeRect(min_x, min_y, max_x - min_x, max_y - min_y)

    window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        full_rect,
        NSWindowStyleMaskBorderless,
        NSBackingStoreBuffered,
        False,
    )
    window.setOpaque_(False)
    window.setBackgroundColor_(NSColor.clearColor())
    window.setHasShadow_(False)
    window.setIgnoresMouseEvents_(True)
    window.setLevel_(NSScreenSaverWindowLevel)
    window.setCollectionBehavior_(
        NSWindowCollectionBehaviorCanJoinAllSpaces
        | NSWindowCollectionBehaviorStationary
        | NSWindowCollectionBehaviorFullScreenAuxiliary
    )

    spider = DetailedProceduralSpider(
        full_rect.size.width,
        full_rect.size.height,
        y_up=True,
    )
    view = SpiderOverlayView.alloc().initWithFrame_spider_(
        NSMakeRect(0, 0, full_rect.size.width, full_rect.size.height), spider
    )
    window.setContentView_(view)
    window.orderFrontRegardless()

    controller = OverlayController.alloc().initWithView_spider_origin_(
        view, spider, (min_x, min_y)
    )
    NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        1.0 / FPS, controller, "tick:", None, True
    )
    NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        0.25, controller, "description", None, True
    )

    signal.signal(signal.SIGINT, lambda _sig, _frame: app.terminate_(None))
    app.run()


def run_windows() -> None:
    import win32con
    import win32gui

    w = win32gui.GetSystemMetrics(0)
    h = win32gui.GetSystemMetrics(1)
    spider = DetailedProceduralSpider(float(w), float(h), y_up=False)

    wc = win32gui.WNDCLASS()
    wc.lpfnWndProc = lambda hwnd, msg, wparam, lparam: (
        win32gui.PostQuitMessage(0) if msg == win32con.WM_DESTROY else win32gui.DefWindowProc(hwnd, msg, wparam, lparam)
    )
    wc.lpszClassName = "AsciiSpiderOverlayWin"
    class_atom = win32gui.RegisterClass(wc)

    ex_style = (
        win32con.WS_EX_LAYERED
        | win32con.WS_EX_TRANSPARENT
        | win32con.WS_EX_TOPMOST
        | win32con.WS_EX_TOOLWINDOW
    )
    hwnd = win32gui.CreateWindowEx(
        ex_style,
        class_atom,
        "ASCII Spider Overlay",
        win32con.WS_POPUP,
        0,
        0,
        w,
        h,
        0,
        0,
        0,
        None,
    )
    key_color = 0x00010101
    win32gui.SetLayeredWindowAttributes(hwnd, key_color, 0, win32con.LWA_COLORKEY)
    win32gui.ShowWindow(hwnd, win32con.SW_SHOW)

    frame_dt = 1.0 / FPS
    last_t = time.perf_counter()

    try:
        while True:
            now = time.perf_counter()
            dt = min(0.05, max(1e-4, now - last_t))
            last_t = now

            win32gui.PumpWaitingMessages()
            try:
                cur_x, cur_y = win32gui.GetCursorPos()
                spider.set_pointer_pos(float(cur_x), float(cur_y))
            except Exception:
                pass

            spider.update(dt)
            grid = spider.rasterize_ascii()

            hdc = win32gui.GetDC(hwnd)
            memdc = win32gui.CreateCompatibleDC(hdc)
            bmp = win32gui.CreateCompatibleBitmap(hdc, w, h)
            win32gui.SelectObject(memdc, bmp)

            brush = win32gui.CreateSolidBrush(key_color)
            win32gui.FillRect(memdc, (0, 0, w, h), brush)
            win32gui.DeleteObject(brush)
            win32gui.SetBkMode(memdc, win32con.TRANSPARENT)

            for (gx, gy), (ch, hex_col, alpha, _prio) in grid.items():
                if alpha <= 0.05:
                    continue
                c = hex_col.lstrip("#")
                r = int(int(c[0:2], 16) * alpha)
                g = int(int(c[2:4], 16) * alpha)
                b = int(int(c[4:6], 16) * alpha)
                win32gui.SetTextColor(memdc, (b << 16) | (g << 8) | r)
                win32gui.TextOut(memdc, int(gx * CELL_W), int(gy * CELL_H), ch)

            win32gui.BitBlt(hdc, 0, 0, w, h, memdc, 0, 0, win32con.SRCCOPY)
            win32gui.DeleteObject(bmp)
            win32gui.DeleteDC(memdc)
            win32gui.ReleaseDC(hwnd, hdc)

            sleep_for = frame_dt - (time.perf_counter() - now)
            if sleep_for > 0:
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        pass


def main() -> None:
    setup_autostart_if_enabled()
    if sys.platform == "darwin":
        run_macos()
    elif sys.platform.startswith("win"):
        run_windows()


if __name__ == "__main__":
    main()