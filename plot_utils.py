"""
Plotting and visualization utilities for Brainlife.io apps.
"""

import matplotlib
import matplotlib.pyplot as plt
import os
import mne


def setup_matplotlib_backend():
    """Set up matplotlib backend."""
    # if running in headless environment, use 'Agg' backend
    if os.environ.get('DISPLAY', '') == '':
        mne.viz.set_browser_backend('matplotlib')
        matplotlib.use('Agg')
    else:
        mne.viz.set_browser_backend('qt')
        matplotlib.use('Qt5Agg')


def create_standard_plot_layout(nrows=1, ncols=1, figsize=None):
    """Create standard plot layout for Brainlife apps.
    
    Parameters
    ----------
    nrows : int
        Number of subplot rows.
    ncols : int  
        Number of subplot columns.
    figsize : tuple, optional
        Figure size (width, height).
        
    Returns
    -------
    fig : matplotlib.figure.Figure
        Figure object.
    axes : matplotlib.axes.Axes or array of Axes
        Axes object(s).
    """
    if figsize is None:
        figsize = (10, 6) if nrows == 1 and ncols == 1 else (12, 8)
        
    fig, axes = plt.subplots(nrows, ncols, figsize=figsize)
    fig.subplots_adjust(hspace=0.3, wspace=0.3)
    
    return fig, axes
