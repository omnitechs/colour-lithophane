import numpy as np

from color_bauble.mapping import medallion_directions, sample_image


def test_front_center_samples_the_middle_of_the_photo():
    image = np.zeros((21, 21, 3))
    image[10, 10] = (0.2, 0.4, 0.8)
    direction = medallion_directions(np.array(0.0), np.array(0.0), 40.0)
    sampled = sample_image(image, direction, projection="centered-front", zoom=1.0)
    assert np.allclose(sampled, [0.2, 0.4, 0.8], atol=1e-6)


def test_centered_front_does_not_use_the_back_of_the_sphere():
    image = np.ones((9, 9, 3))
    direction = np.array([0.0, 0.0, -1.0])
    sampled = sample_image(image, direction, projection="centered-front", fill=(0.1, 0.2, 0.3))
    assert np.allclose(sampled, [0.1, 0.2, 0.3])


def test_equirectangular_front_is_the_image_center():
    image = np.zeros((11, 21, 3))
    image[5, 10] = (1.0, 0.0, 0.0)
    sampled = sample_image(image, np.array([0.0, 0.0, 1.0]), projection="equirectangular")
    assert sampled[0] > 0.9
