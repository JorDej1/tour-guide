"""Tests for energy-rate loading and battery-cost estimates."""

import pytest

from tour_guide_shared.energy_model_core import EnergyRates, load_rates


def test_estimate_cost_combines_distance_and_duration():
    rates = EnergyRates(alpha_pct_per_m=2.0, beta_pct_per_s=0.1)

    assert rates.estimate_cost(distance_m=3.0, duration_s=20.0) == pytest.approx(8.0)


@pytest.mark.parametrize(
    ('distance_m', 'duration_s'),
    [(-1.0, 1.0), (1.0, -1.0), (float('nan'), 1.0), (1.0, float('inf'))],
)
def test_estimate_cost_rejects_invalid_inputs(distance_m, duration_s):
    rates = EnergyRates(alpha_pct_per_m=2.0, beta_pct_per_s=0.1)

    with pytest.raises(ValueError):
        rates.estimate_cost(distance_m, duration_s)


def test_load_rates_reads_yaml(tmp_path):
    rates_file = tmp_path / 'rates.yaml'
    rates_file.write_text(
        'alpha_pct_per_m: 1.25\nbeta_pct_per_s: 0.05\n',
        encoding='utf-8')

    assert load_rates(rates_file) == EnergyRates(1.25, 0.05)


@pytest.mark.parametrize(
    ('yaml_content', 'error'),
    [
        ('alpha_pct_per_m: 1.0\n', 'missing: beta_pct_per_s'),
        (
            'alpha_pct_per_m: -1.0\nbeta_pct_per_s: 0.1\n',
            'alpha_pct_per_m must be a finite, non-negative number',
        ),
        (
            'alpha_pct_per_m: 1.0\nbeta_pct_per_s: .nan\n',
            'beta_pct_per_s must be a finite, non-negative number',
        ),
        (
            'alpha_pct_per_m: 1.0\nbeta_pct_per_s: 0.1\nextra: 3\n',
            'unknown fields: extra',
        ),
    ],
)
def test_load_rates_rejects_invalid_yaml(tmp_path, yaml_content, error):
    rates_file = tmp_path / 'rates.yaml'
    rates_file.write_text(yaml_content, encoding='utf-8')

    with pytest.raises(ValueError, match=error):
        load_rates(rates_file)
