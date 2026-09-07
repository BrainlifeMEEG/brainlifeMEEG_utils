"""
Offscreen 3D rendering utilities for Brainlife.io apps.

Source-localization apps (coregistration, forward-model alignment plots,
brain-surface/label renders) run headless on the compute cluster but still
need MNE's PyVista/pyvistaqt 3D plots for their reports. MNE's own offscreen
support isn't quite enough for that: some call paths (notably
mne.viz.plot_alignment()) don't thread an off_screen flag through to the
plotter they create, and the default window-close behavior tears down the
render context after the first show(), making every later render a no-op.
"""

import sys


def setup_offscreen_3d_backend():
    """Patch MNE's pyvistaqt 3D backend to render fully offscreen.

    Call this once, before any mne.viz 3D plotting call (plot_alignment(),
    Brain(), etc.), on a machine with no display. Raises if PyVista/pyvistaqt
    or a QApplication can't be set up, so callers should wrap it in the same
    try/except they'd use around any other optional-3D-plot step:

        try:
            setup_offscreen_3d_backend()
            fig = mne.viz.plot_alignment(...)
            ...
        except Exception as e:
            add_info_to_product(report_items, f"3D plot unavailable: {e}", "warning")

    Safe to call more than once per process (idempotent monkey-patching).
    """
    import mne

    # Pre-create QApplication so MNE's _display_is_valid() check is bypassed
    from qtpy.QtWidgets import QApplication
    QApplication.instance() or QApplication(sys.argv)

    import pyvista as pv
    pv.OFF_SCREEN = True
    mne.viz.set_3d_backend('pyvistaqt')

    # Always create pyvista.Plotter(off_screen=True) instead of
    # BackgroundPlotter — plot_alignment() doesn't pass off_screen through,
    # so MNE's own offscreen patch misses it and BackgroundPlotter renders
    # black without hardware GL.
    from mne.viz.backends._pyvista import (
        PyVistaFigure, Plotter as PVPlotter, _PyVistaRenderer, _ALL_PLOTTERS,
    )
    import mne.viz.backends.renderer as renderer_mod

    def _patched_build(self):
        if self._plotter is None:
            store_filtered = {k: v for k, v in self.store.items()
                              if k in ('window_size', 'shape', 'border', 'multi_samples')}
            plotter = PVPlotter(off_screen=True, **store_filtered)
            plotter.background_color = self.background_color
            self._plotter = plotter
            try:
                _ALL_PLOTTERS[plotter._id_name] = plotter
            except AttributeError:
                pass
        if self.plotter.iren is not None:
            self.plotter.iren.initialize()

            def safe_update(stime=1, force_redraw=True):
                self.plotter.render()
            self.plotter.update = safe_update
        return self.plotter

    PyVistaFigure._build = _patched_build

    class _OffscreenRenderer(_PyVistaRenderer):
        _kind = 'pyvistaqt'

        def show(self):
            # Normally renderer.show() calls plotter.show(auto_close=True),
            # which destroys the render window immediately -- making all
            # subsequent renders no-ops. Keep the window open instead.
            self.figure.plotter.show(auto_close=False)

        def __getattr__(self, name):
            # Window/dock/toolbar setup calls assume a real GUI window;
            # no-op anything that's clearly in that category rather than
            # enumerating every such method MNE might call.
            if name.startswith(('_window_', '_dock_', '_enable_', '_disable_')):
                return lambda *a, **kw: None
            raise AttributeError(name)

    renderer_mod.backend._Renderer = _OffscreenRenderer
