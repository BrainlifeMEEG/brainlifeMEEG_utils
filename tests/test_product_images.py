"""Unit tests for the image handling of report_utils (synthetic images only)."""

import base64
import io
import json
import os
import sys
import types

import numpy as np
import pytest
from PIL import Image

# report_utils is loaded under a stand-in package so the other (plotting) modules in
# __init__.py are not imported.
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
package = types.ModuleType('brainlife_utils')
package.__path__ = [ROOT]
sys.modules['brainlife_utils'] = package
from brainlife_utils import report_utils  # noqa: E402
from brainlife_utils.report_utils import (  # noqa: E402
    PRODUCT_IMAGE_MAX_WIDTH, PRODUCT_JSON_MAX_BYTES, add_image_to_product, create_product_json)


def make_png(width, height, mode='RGB', seed=0):
    """Noisy image: compresses badly, so file size follows the pixel count."""
    rng = np.random.default_rng(seed)
    channels = len(mode)
    pixels = rng.integers(0, 256, size=(height, width, channels), dtype=np.uint8)
    if channels == 1:
        pixels = pixels[:, :, 0]
    buffer = io.BytesIO()
    Image.fromarray(pixels, mode).save(buffer, format='PNG')
    return buffer.getvalue()


def make_plot_png(seed, dpi=200):
    """A line plot of 12 random traces, like the figures the apps produce."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    rng = np.random.default_rng(seed)
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(np.cumsum(rng.standard_normal((300, 12)), axis=0))
    buffer = io.BytesIO()
    fig.savefig(buffer, format='PNG', dpi=dpi)
    plt.close(fig)
    return buffer.getvalue()


def decode(item):
    return Image.open(io.BytesIO(base64.b64decode(item['base64'])))


def test_large_file_is_downscaled_keeping_aspect_ratio(tmp_path):
    path = tmp_path / 'big.png'
    path.write_bytes(make_png(2400, 1200))
    items = []
    add_image_to_product(items, 'big', filepath=str(path))
    image = decode(items[0])
    assert image.width == PRODUCT_IMAGE_MAX_WIDTH
    assert image.height == PRODUCT_IMAGE_MAX_WIDTH // 2
    # the file on disk (out_figs) is untouched
    assert Image.open(path).size == (2400, 1200)


def test_small_image_is_not_upscaled_and_not_reencoded():
    png = make_png(400, 300)
    b64 = base64.b64encode(png).decode()
    items = []
    add_image_to_product(items, 'small', base64_data=b64)
    assert items[0]['base64'] == b64


def test_base64_input_is_downscaled_too():
    b64 = base64.b64encode(make_png(1800, 900)).decode()
    items = []
    add_image_to_product(items, 'from base64', base64_data=b64)
    assert decode(items[0]).width == PRODUCT_IMAGE_MAX_WIDTH


def test_transparency_is_preserved():
    items = []
    add_image_to_product(items, 'rgba', base64_data=base64.b64encode(make_png(1800, 900, 'RGBA')).decode())
    assert decode(items[0]).mode == 'RGBA'


def test_fully_opaque_alpha_channel_is_dropped_losslessly():
    png = make_png(400, 300, 'RGBA')
    opaque = Image.open(io.BytesIO(png))
    opaque.putalpha(255)
    buffer = io.BytesIO()
    opaque.save(buffer, format='PNG')
    items = []
    add_image_to_product(items, 'opaque rgba', base64_data=base64.b64encode(buffer.getvalue()).decode())
    image = decode(items[0])
    assert image.mode == 'RGB' and image.size == (400, 300)
    assert np.array_equal(np.asarray(image), np.asarray(opaque.convert('RGB')))


def test_palette_image_is_downscaled():
    palette = Image.fromarray(np.random.default_rng(1).integers(0, 256, size=(900, 1800), dtype=np.uint8), 'L')
    buffer = io.BytesIO()
    palette.convert('P').save(buffer, format='PNG')
    items = []
    add_image_to_product(items, 'palette', base64_data=base64.b64encode(buffer.getvalue()).decode())
    assert decode(items[0]).width == PRODUCT_IMAGE_MAX_WIDTH


def test_undecodable_image_is_a_value_error():
    with pytest.raises(ValueError):
        add_image_to_product([], 'bad', base64_data=base64.b64encode(b'not a png').decode())


def test_many_large_images_stay_under_the_size_limit(tmp_path, capfd):
    items = []
    for i in range(14):
        add_image_to_product(items, f'figure {i}', base64_data=base64.b64encode(make_plot_png(i)).decode())
    output = tmp_path / 'product.json'
    create_product_json(items, str(output))
    assert output.stat().st_size <= PRODUCT_JSON_MAX_BYTES
    written = json.loads(output.read_text())['brainlife']
    assert [item['name'] for item in written] == [f'figure {i}' for i in range(14)]
    assert 'images reduced' in capfd.readouterr().err
    # the caller's items are not modified
    assert decode(items[0]).width == PRODUCT_IMAGE_MAX_WIDTH


def test_images_that_cannot_fit_are_left_out_with_a_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(report_utils, '_MIN_IMAGE_WIDTH', PRODUCT_IMAGE_MAX_WIDTH)  # no room to shrink
    items = []
    add_image_to_product(items, 'small one', base64_data=base64.b64encode(make_png(300, 300, seed=1)).decode())
    for i in range(3):
        add_image_to_product(items, f'big {i}', base64_data=base64.b64encode(make_png(2000, 2000, seed=i + 2)).decode())
    output = tmp_path / 'product.json'
    create_product_json(items, str(output))
    assert output.stat().st_size <= PRODUCT_JSON_MAX_BYTES
    written = json.loads(output.read_text())['brainlife']
    names = [item.get('name') for item in written]
    assert 'small one' in names
    assert written[-1]['type'] == 'warning' and 'big' in written[-1]['msg']


def test_product_json_under_the_limit_is_written_as_given(tmp_path, capfd):
    items = []
    add_image_to_product(items, 'one', base64_data=base64.b64encode(make_png(500, 400)).decode())
    output = tmp_path / 'product.json'
    create_product_json(items, str(output))
    assert json.loads(output.read_text())['brainlife'] == items
    assert capfd.readouterr().err == ''
