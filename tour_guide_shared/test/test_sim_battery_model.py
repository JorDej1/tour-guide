"""Tests for the simulated battery drain model."""

import pytest

from tour_guide_shared.sim_battery_model import BatteryModel


def make_model(start=1.0, per_meter=0.02, per_second=0.001, charge=0.01):
    return BatteryModel(
        start_percentage=start,
        drain_per_meter=per_meter,
        drain_per_second=per_second,
        charge_per_second=charge)


def test_starts_at_start_percentage():
    assert make_model(start=0.6).percentage == pytest.approx(0.6)


def test_driving_drains_by_distance():
    model = make_model(per_second=0.0)
    model.update(distance_m=5.0, elapsed_s=0.0)
    assert model.percentage == pytest.approx(1.0 - 5.0 * 0.02)


def test_idling_drains_by_time():
    model = make_model(per_meter=0.0)
    model.update(distance_m=0.0, elapsed_s=60.0)
    assert model.percentage == pytest.approx(1.0 - 60.0 * 0.001)


def test_drain_matches_energy_model_formula():
    model = make_model()
    model.update(distance_m=3.0, elapsed_s=20.0)
    assert model.percentage == pytest.approx(1.0 - (0.02 * 3.0 + 0.001 * 20.0))


def test_never_drops_below_empty():
    model = make_model(start=0.05)
    model.update(distance_m=100.0, elapsed_s=100.0)
    assert model.percentage == 0.0


def test_charges_while_docked_and_ignores_distance():
    model = make_model(start=0.5)
    model.update(distance_m=10.0, elapsed_s=10.0, docked=True)
    assert model.percentage == pytest.approx(0.5 + 10.0 * 0.01)


def test_never_charges_above_full():
    model = make_model(start=0.95)
    model.update(distance_m=0.0, elapsed_s=1000.0, docked=True)
    assert model.percentage == 1.0


def test_reset_sets_new_charge():
    model = make_model(start=0.2)
    model.reset(0.8)
    assert model.percentage == pytest.approx(0.8)


@pytest.mark.parametrize('start', [-0.1, 1.5])
def test_rejects_start_outside_zero_to_one(start):
    with pytest.raises(ValueError, match='between 0.0 and 1.0'):
        make_model(start=start)


def test_rejects_negative_rates():
    with pytest.raises(ValueError, match='must not be negative'):
        make_model(per_meter=-0.01)


def test_rejects_negative_update_inputs():
    with pytest.raises(ValueError, match='must not be negative'):
        make_model().update(distance_m=-1.0, elapsed_s=1.0)