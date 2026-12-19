"""Small, code-drawn Fluent-style widgets shared by every client screen."""
from __future__ import annotations

import math

import pygame

from .theme import (ACCENTS, BG_BOTTOM, BG_TOP, CARD, CARD_HOVER, DANGER, DIM, LINE,
                    MUTED, PANEL, PANEL_SOFT, TEXT, mix, tint)

_FONT_CACHE: dict[tuple[int, bool], pygame.font.Font] = {}


def font(size: int, bold: bool = False) -> pygame.font.Font:
    key = (int(size), bool(bold))
    if key not in _FONT_CACHE:
        # SysFont falls back to Pygame's bundled sans font when Segoe UI is absent.
        _FONT_CACHE[key] = pygame.font.SysFont('segoeui', int(size), bold=bold)
    return _FONT_CACHE[key]


def text(surface, value, pos, size=16, color=TEXT, bold=False, anchor='topleft', width=None):
    value = str(value)
    label = font(size, bold)
    if width and label.size(value)[0] > width:
        while len(value) > 3 and label.size(value + '...')[0] > width:
            value = value[:-1]
        value = value.rstrip() + '...'
    image = label.render(value, True, color)
    rect = image.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    surface.blit(image, rect)
    return rect


def paragraph(surface, value, rect, size=15, color=MUTED, bold=False, line_gap=5, max_lines=None):
    """Word-wrap text inside rect. Return the y position after the last line."""
    label = font(size, bold)
    x, y = rect.x, rect.y
    lines = 0
    for source in str(value).splitlines():
        current = ''
        for word in source.split():
            candidate = word if not current else current + ' ' + word
            if current and label.size(candidate)[0] > rect.width:
                text(surface, current, (x, y), size, color, bold)
                y += label.get_linesize() + line_gap
                lines += 1
                current = word
            else:
                current = candidate
        if current or not source:
            if max_lines is not None and lines >= max_lines:
                return y
            text(surface, current, (x, y), size, color, bold)
            y += label.get_linesize() + line_gap
            lines += 1
    return y


def gradient(size, top=BG_TOP, bottom=BG_BOTTOM, horizontal=False):
    width, height = int(size[0]), int(size[1])
    surface = pygame.Surface((width, height)).convert()
    if horizontal:
        for x in range(width):
            ratio = x / max(1, width - 1)
            pygame.draw.line(surface, mix(top, bottom, ratio), (x, 0), (x, height))
    else:
        for y in range(height):
            ratio = y / max(1, height - 1)
            pygame.draw.line(surface, mix(top, bottom, ratio), (0, y), (width, y))
    return surface


def panel(surface, rect, fill=PANEL, border=LINE, radius=18, shadow=True):
    rect = pygame.Rect(rect)
    if shadow:
        pygame.draw.rect(surface, (4, 6, 13), rect.move(0, 5), border_radius=radius)
    pygame.draw.rect(surface, fill, rect, border_radius=radius)
    if border is not None:
        pygame.draw.rect(surface, border, rect, 1, border_radius=radius)


def pill(surface, rect, fill, border=None, radius=None):
    rect = pygame.Rect(rect)
    radius = rect.height // 2 if radius is None else radius
    pygame.draw.rect(surface, fill, rect, border_radius=radius)
    if border is not None:
        pygame.draw.rect(surface, border, rect, 1, border_radius=radius)


def toggle(surface, rect, enabled, accent_color, disabled=False):
    rect = pygame.Rect(rect)
    track = tint(accent_color, 0.75) if enabled and not disabled else LINE
    if disabled:
        track = mix(LINE, PANEL, 0.35)
    pygame.draw.rect(surface, track, rect, border_radius=rect.height // 2)
    knob = rect.height // 2 - 4
    x = rect.right - rect.height // 2 if enabled else rect.left + rect.height // 2
    pygame.draw.circle(surface, (10, 14, 24) if enabled and not disabled else MUTED, (x, rect.centery), knob)


def button(surface, rect, label, accent_color, primary=False, hovered=False, disabled=False,
           sublabel=None, size=17):
    rect = pygame.Rect(rect)
    if disabled:
        fill, border, label_color = mix(CARD, PANEL, 0.4), LINE, DIM
    elif primary:
        fill = tint(accent_color, 1.12) if hovered else accent_color
        border = tint(accent_color, 1.25)
        label_color = (10, 16, 27)
    else:
        fill = CARD_HOVER if hovered else CARD
        border = tint(accent_color, 0.9) if hovered else LINE
        label_color = TEXT
    pygame.draw.rect(surface, fill, rect, border_radius=13)
    pygame.draw.rect(surface, border, rect, 1, border_radius=13)
    if sublabel:
        text(surface, label, (rect.x + 20, rect.centery - 1), size, label_color, bold=primary, anchor='midleft')
        text(surface, sublabel, (rect.right - 18, rect.centery), max(10, size - 5),
             (10, 16, 27) if primary else DIM, bold=True, anchor='midright')
    else:
        text(surface, label, rect.center, size, label_color, bold=True, anchor='center')
    return rect


def draw_cube(surface, center, size, primary, secondary, ticks=0.0, glow=True, float_amp=6.0):
    """Draw the client's isometric cube mark with glow and an orbit line."""
    cx, cy = center
    bob = math.sin(ticks * 1.5) * float_amp
    cy += bob
    s = float(size)

    if glow:
        radius = int(s * 2.2)
        halo = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        for step in range(7, 0, -1):
            pygame.draw.circle(halo, (*mix(primary, secondary, step / 8), 5), (radius, radius),
                               int(radius * step / 7.5))
        surface.blit(halo, (int(cx - radius), int(cy - radius)))

    # Orbit ring and two satellites.
    orbit = pygame.Rect(0, 0, int(s * 3.0), int(s * 1.15))
    orbit.center = (int(cx), int(cy + s * 0.05))
    pygame.draw.ellipse(surface, mix(LINE, primary, 0.25), orbit, 1)
    for index, phase in enumerate((0.0, math.pi)):
        angle = ticks * 0.55 + phase
        ox = int(orbit.centerx + math.cos(angle) * orbit.width * 0.48)
        oy = int(orbit.centery + math.sin(angle) * orbit.height * 0.46)
        pygame.draw.circle(surface, secondary if index else primary, (ox, oy), max(3, int(s * 0.055)))

    top = [(cx, cy - s * 0.98), (cx + s * 0.87, cy - s * 0.49), (cx, cy), (cx - s * 0.87, cy - s * 0.49)]
    left = [(cx - s * 0.87, cy - s * 0.49), (cx, cy), (cx, cy + s * 0.98), (cx - s * 0.87, cy + s * 0.49)]
    right = [(cx + s * 0.87, cy - s * 0.49), (cx, cy), (cx, cy + s * 0.98), (cx + s * 0.87, cy + s * 0.49)]
    for points, fill in ((top, tint(primary, 1.08)),
                         (left, tint(mix(primary, secondary, 0.35), 0.58)),
                         (right, tint(mix(primary, secondary, 0.55), 0.82))):
        pygame.draw.polygon(surface, fill, points)
    edge = tint(primary, 0.45)
    pygame.draw.lines(surface, edge, True, top, 2)
    pygame.draw.lines(surface, edge, True, left, 2)
    pygame.draw.lines(surface, edge, True, right, 2)
    # Inner facet: a smaller diamond on the top face and a glowing core.
    inner = [(cx, cy - s * 0.62), (cx + s * 0.36, cy - s * 0.44), (cx, cy - s * 0.26),
             (cx - s * 0.36, cy - s * 0.44)]
    pygame.draw.polygon(surface, mix(tint(primary, 1.15), TEXT, 0.18), inner)
    pygame.draw.lines(surface, edge, True, inner, 1)
    pygame.draw.circle(surface, (250, 253, 255), (int(cx), int(cy + s * 0.42)), max(2, int(s * 0.05)))
    return (int(cx), int(cy))


def close_button(surface, rect, hovered=False):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surface, CARD_HOVER if hovered else CARD, rect, border_radius=9)
    cx, cy = rect.center
    extent = max(4, rect.width // 5)
    color = DANGER if hovered else TEXT
    for offset in (-1, 0, 1):
        pygame.draw.line(surface, color, (cx - extent, cy - extent + offset), (cx + extent, cy + extent + offset), 2)
        pygame.draw.line(surface, color, (cx + extent, cy - extent + offset), (cx - extent, cy + extent + offset), 2)


__all__ = ['font', 'text', 'paragraph', 'gradient', 'panel', 'pill', 'toggle', 'button',
           'draw_cube', 'close_button', 'ACCENTS', 'PANEL_SOFT']
