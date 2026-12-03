"""Load and validate tour stops from YAML."""

import math
import yaml


_REQUIRED_FIELDS = ('name', 'x', 'y', 'yaw', 'priority', 'narration')
_OPTIONAL_DEFAULTS = {
    'stop_time_seconds': 0.0,
    'order': '',
    'tag_id': -1,
}
_ALLOWED_FIELDS = set(_REQUIRED_FIELDS) | set(_OPTIONAL_DEFAULTS)


def load_stops(stops_file):
    """Read and validate stop entries from a YAML file."""
    try:
        with open(stops_file, encoding='utf-8') as yaml_file:
            data = yaml.safe_load(yaml_file)
    except OSError as exc:
        raise ValueError(
            f'Could not read stops file "{stops_file}": {exc}') from exc
    except yaml.YAMLError as exc:
        raise ValueError(
            f'Could not parse stops file "{stops_file}": {exc}') from exc

    if not isinstance(data, dict) or not isinstance(data.get('stops'), list):
        raise ValueError('The YAML document must contain a "stops" list.')
    if not data['stops']:
        raise ValueError('The "stops" list must contain at least one stop.')

    stops = []
    seen_names = set()
    for index, entry in enumerate(data['stops']):
        location = f'stops[{index}]'
        if not isinstance(entry, dict):
            raise ValueError(f'{location} must be a mapping.')

        unknown_fields = set(entry) - _ALLOWED_FIELDS
        if unknown_fields:
            unknown = ', '.join(sorted(unknown_fields))
            raise ValueError(f'{location} has unknown fields: {unknown}.')

        missing_fields = [
            field for field in _REQUIRED_FIELDS if field not in entry]
        if missing_fields:
            missing = ', '.join(missing_fields)
            raise ValueError(f'{location} is missing required fields: {missing}.')

        stop = dict(_OPTIONAL_DEFAULTS)
        stop.update(entry)
        _validate_stop(stop, location)

        if stop['name'] in seen_names:
            raise ValueError(f'{location} has duplicate name "{stop["name"]}".')
        seen_names.add(stop['name'])
        stops.append(stop)

    return stops


def _validate_stop(stop, location):
    name = stop['name']
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f'{location}.name must be a non-empty string.')

    if not isinstance(stop['narration'], str):
        raise ValueError(f'{location}.narration must be a string.')

    for field in ('x', 'y', 'yaw', 'stop_time_seconds'):
        value = stop[field]
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value)):
            raise ValueError(f'{location}.{field} must be a finite number.')
    if stop['stop_time_seconds'] < 0:
        raise ValueError(f'{location}.stop_time_seconds must not be negative.')

    priority = stop['priority']
    if isinstance(priority, bool) or not isinstance(priority, int):
        raise ValueError(f'{location}.priority must be an integer.')

    tag_id = stop['tag_id']
    if isinstance(tag_id, bool) or not isinstance(tag_id, int) or tag_id < -1:
        raise ValueError(f'{location}.tag_id must be an integer of at least -1.')

    if stop['order'] not in ('', 'first', 'last'):
        raise ValueError(
            f'{location}.order must be "", "first", or "last".')
