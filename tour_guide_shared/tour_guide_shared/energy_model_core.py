"""Rate loading and cost calculation for the energy model."""

from dataclasses import dataclass
import math

import yaml


@dataclass(frozen=True)
class EnergyRates:
    """Battery drain rates in percentage points per meter and second."""

    alpha_pct_per_m: float
    beta_pct_per_s: float

    def __post_init__(self):
        _validate_rate('alpha_pct_per_m', self.alpha_pct_per_m)
        _validate_rate('beta_pct_per_s', self.beta_pct_per_s)

    def estimate_cost(self, distance_m, duration_s):
        """Estimate battery use in percentage points for a leg."""
        _validate_measurement('distance_m', distance_m)
        _validate_measurement('duration_s', duration_s)
        cost = (
            self.alpha_pct_per_m * distance_m
            + self.beta_pct_per_s * duration_s)
        if not math.isfinite(cost):
            raise ValueError('Estimated battery cost must be finite.')
        return cost


def load_rates(rates_file):
    """Load and validate alpha and beta rates from YAML."""
    try:
        with open(rates_file, encoding='utf-8') as yaml_file:
            data = yaml.safe_load(yaml_file)
    except OSError as exc:
        raise ValueError(
            f'Could not read energy rates file "{rates_file}": {exc}') from exc
    except yaml.YAMLError as exc:
        raise ValueError(
            f'Could not parse energy rates file "{rates_file}": {exc}') from exc

    if not isinstance(data, dict):
        raise ValueError('Energy rates YAML must contain a mapping.')

    expected = {'alpha_pct_per_m', 'beta_pct_per_s'}
    missing = expected - set(data)
    unknown = set(data) - expected
    if missing:
        raise ValueError(
            'Energy rates YAML is missing: ' + ', '.join(sorted(missing)) + '.')
    if unknown:
        raise ValueError(
            'Energy rates YAML has unknown fields: '
            + ', '.join(sorted(unknown)) + '.')

    try:
        return EnergyRates(
            alpha_pct_per_m=data['alpha_pct_per_m'],
            beta_pct_per_s=data['beta_pct_per_s'])
    except (TypeError, ValueError) as exc:
        raise ValueError(f'Invalid energy rates: {exc}') from exc


def _validate_rate(name, value):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < 0):
        raise ValueError(f'{name} must be a finite, non-negative number.')


def _validate_measurement(name, value):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < 0):
        raise ValueError(f'{name} must be a finite, non-negative number.')
