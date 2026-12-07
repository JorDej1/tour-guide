class BatteryModel:
    """Track a simulated battery charge from 0.0 (empty) to 1.0 (full).

    Drain uses the same form as the energy model:
        used = drain_per_meter * distance + drain_per_second * time
    While the robot is docked, the battery charges instead of draining.
    """

    def __init__(self, start_percentage, drain_per_meter,
                 drain_per_second, charge_per_second):
        _check_fraction('start_percentage', start_percentage)
        _check_non_negative('drain_per_meter', drain_per_meter)
        _check_non_negative('drain_per_second', drain_per_second)
        _check_non_negative('charge_per_second', charge_per_second)

        self.drain_per_meter = float(drain_per_meter)
        self.drain_per_second = float(drain_per_second)
        self.charge_per_second = float(charge_per_second)
        self.percentage = float(start_percentage)

    def update(self, distance_m, elapsed_s, docked=False):
        """Advance the battery by one step and return the new charge."""
        _check_non_negative('distance_m', distance_m)
        _check_non_negative('elapsed_s', elapsed_s)

        if docked:
            change = self.charge_per_second * elapsed_s
        else:
            change = -(self.drain_per_meter * distance_m +
                       self.drain_per_second * elapsed_s)

        self.percentage = min(1.0, max(0.0, self.percentage + change))
        return self.percentage

    def reset(self, percentage):
        """Set the charge to a new value, for example after a demo."""
        _check_fraction('percentage', percentage)
        self.percentage = float(percentage)


def _check_fraction(name, value):
    if not 0.0 <= value <= 1.0:
        raise ValueError(f'{name} must be between 0.0 and 1.0, got {value}.')


def _check_non_negative(name, value):
    if value < 0:
        raise ValueError(f'{name} must not be negative, got {value}.')