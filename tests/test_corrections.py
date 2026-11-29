import numpy as np
import os, sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.preprocessing.s2_corrections import (
    apply_offset,
    dn_to_reflectance,
    needs_offset,
    ndvi,
    scl_valid_mask,
    valid_pixel_fraction,
)


def test_needs_offset_boundary():
    assert needs_offset("04.00") is True
    assert needs_offset("05.09") is True
    assert needs_offset("03.01") is False
    assert needs_offset(None) is False  # conservative: unknown -> no offset


def test_apply_offset_subtracts_1000_only_for_new_baseline():
    dn = np.array([[1500, 2000], [3000, 500]], dtype="float32")
    new = apply_offset(dn, "04.00")
    assert np.allclose(new, [[500, 1000], [2000, 0]])  # clipped at 0
    old = apply_offset(dn, "03.01")
    assert np.allclose(old, dn)  # unchanged


def test_offset_does_not_mutate_input():
    dn = np.array([1500.0], dtype="float32")
    _ = apply_offset(dn, "04.00")
    assert dn[0] == 1500.0


def test_dn_to_reflectance():
    dn = np.array([2500.0], dtype="float32")
    r_new = dn_to_reflectance(dn, "04.00")  # (2500-1000)/10000 = 0.15
    assert np.isclose(r_new[0], 0.15)
    r_old = dn_to_reflectance(dn, "03.01")  # 2500/10000 = 0.25
    assert np.isclose(r_old[0], 0.25)


def test_scl_masking():
    scl = np.array([[4, 3], [8, 9], [10, 5]])
    valid = scl_valid_mask(scl)
    # 4 and 5 valid; 3,8,9,10 dropped
    assert valid.tolist() == [[True, False], [False, False], [False, True]]
    assert np.isclose(valid_pixel_fraction(scl), 2 / 6)


def test_ndvi():
    red = np.array([0.1])
    nir = np.array([0.3])
    assert np.isclose(ndvi(red, nir)[0], 0.5)
    # divide by zero safe
    assert ndvi(np.array([0.0]), np.array([0.0]))[0] == 0.0
