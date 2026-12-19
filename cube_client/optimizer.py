"""Solo-session CPE tuning and optimizer, adapted from NuttyMod Client 1.0.2 (CC0).

The optimizer is owned by this client, so it has no Root or Root Mode gate. It
still applies only to solo sessions and always restores the engine state that
existed before the client touched it.
"""
from __future__ import annotations


class CPEConfiguration:
    """Own temporary settings for one engine, retaining its original configuration."""

    def __init__(self, engine):
        self.engine = engine
        self.space = getattr(engine, 'space', None)
        self.particles = getattr(engine, 'particles', None)
        self.supported = (self.space is not None and hasattr(self.space, 'iterations')
                          and self.particles is not None and hasattr(self.particles, 'max_particles'))
        self.active = False
        self.forced_fast = False
        self.native_fast = callable(getattr(engine, 'set_fast_mode', None))
        self.original: dict = {}
        self.capture()

    def capture(self) -> None:
        if self.supported:
            self.original = {
                'iterations': self.space.iterations,
                'particles': self.particles.max_particles,
                'fast': getattr(self.engine, 'fast_mode', False),
                'step': getattr(self.engine, '_fixed_step', None),
            }

    def restore(self) -> None:
        if not self.active:
            return
        try:
            if self.forced_fast and self.native_fast:
                self.engine.set_fast_mode(self.original['fast'])
            if self.supported:
                self.space.iterations = self.original['iterations']
                self.particles.max_particles = self.original['particles']
                if self.original.get('step') is not None:
                    self.set_step(self.original['step'])
        finally:
            self.active = self.forced_fast = False

    def set_step(self, value) -> None:
        if getattr(self.engine, '_fixed_step', None) != value:
            self.engine._fixed_step = value
            if hasattr(self.engine, '_accumulator'):
                self.engine._accumulator = 0.0

    def apply(self, settings, optimizer: bool) -> bool:
        if not self.supported:
            return False
        if not settings.get('cpe_enabled') and not optimizer:
            self.restore()
            return False
        # Turn off only the Fast CPE state this client forced when the optimizer
        # is switched off; a pre-existing game setting is left alone.
        if self.forced_fast and not optimizer and self.native_fast:
            self.engine.set_fast_mode(self.original['fast'])
            self.forced_fast = False
        self.active = True
        self.forced_fast = optimizer
        iterations = settings['cpe_iterations'] if settings.get('cpe_enabled') else self.original['iterations']
        limit = settings['cpe_particle_limit'] if settings.get('cpe_enabled') else self.original['particles']
        step = 1 / settings['cpe_step_hz'] if settings.get('cpe_enabled') else self.original.get('step')
        if optimizer:
            if self.native_fast:
                # Re-assert Fast CPE if another game control switches it off.
                if getattr(self.engine, 'fast_mode', None) is not True:
                    self.engine.set_fast_mode(True)
            iterations = min(iterations, 12 if self.native_fast else 6)
            limit = min(limit, self.original['particles'], 800)
            step = 1 / 120
        if settings.get('cpe_enabled') and not settings.get('cpe_particles'):
            limit = 0
        self.space.iterations = iterations
        self.particles.max_particles = limit
        live_particles = getattr(self.particles, 'particles', None)
        if isinstance(live_particles, list) and len(live_particles) > limit:
            del live_particles[limit:]
        if self.original.get('step') is not None:
            self.set_step(step)
        return optimizer
