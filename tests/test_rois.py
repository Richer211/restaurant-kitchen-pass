from vision.rois import pixel_box


def test_pixel_box_stays_inside_frame():
    x, y, w, h = pixel_box({"x": 0.1, "y": 0.2, "w": 0.25, "h": 0.3}, 1000, 800)
    assert (x, y, w, h) == (100, 160, 250, 240)


def test_pixel_box_clips_overflow():
    x, y, w, h = pixel_box({"x": 0.9, "y": 0.9, "w": 0.3, "h": 0.3}, 100, 100)
    assert x + w <= 100
    assert y + h <= 100
    assert w >= 1 and h >= 1
