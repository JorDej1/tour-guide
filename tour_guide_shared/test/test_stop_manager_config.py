"""Tests for stop-manager YAML loading and validation."""

import pytest

from tour_guide_shared.stop_manager_config import load_stops


def test_load_stops_applies_optional_defaults(tmp_path):
    stops_file = tmp_path / 'stops.yaml'
    stops_file.write_text(
        'stops:\n'
        '  - name: Entrance\n'
        '    x: 1.2\n'
        '    y: -0.5\n'
        '    yaw: 1.57\n'
        '    priority: 3\n'
        '    narration: Welcome\n',
        encoding='utf-8')

    stops = load_stops(stops_file)

    assert stops == [{
        'name': 'Entrance',
        'x': 1.2,
        'y': -0.5,
        'yaw': 1.57,
        'priority': 3,
        'narration': 'Welcome',
        'stop_time_seconds': 0.0,
        'order': '',
        'tag_id': -1,
    }]


@pytest.mark.parametrize(
    ('yaml_content', 'error'),
    [
        ('other: []\n', 'must contain a "stops" list'),
        ('stops: []\n', 'at least one stop'),
        ('stops:\n  - name: Entrance\n', 'missing required fields'),
        (
            'stops:\n'
            '  - name: Entrance\n'
            '    x: 0\n'
            '    y: 0\n'
            '    yaw: 0\n'
            '    priority: 1\n'
            '    narration: Welcome\n'
            '    priorty: 2\n',
            'unknown fields: priorty',
        ),
        (
            'stops:\n'
            '  - name: Entrance\n'
            '    x: .nan\n'
            '    y: 0\n'
            '    yaw: 0\n'
            '    priority: 1\n'
            '    narration: Welcome\n',
            'x must be a finite number',
        ),
    ],
)
def test_load_stops_rejects_invalid_data(tmp_path, yaml_content, error):
    stops_file = tmp_path / 'stops.yaml'
    stops_file.write_text(yaml_content, encoding='utf-8')

    with pytest.raises(ValueError, match=error):
        load_stops(stops_file)


def test_load_stops_rejects_duplicate_names(tmp_path):
    stops_file = tmp_path / 'stops.yaml'
    stops_file.write_text(
        'stops:\n'
        '  - &stop\n'
        '    name: Entrance\n'
        '    x: 0\n'
        '    y: 0\n'
        '    yaw: 0\n'
        '    priority: 1\n'
        '    narration: Welcome\n'
        '  - <<: *stop\n',
        encoding='utf-8')

    with pytest.raises(ValueError, match='duplicate name'):
        load_stops(stops_file)
