# Battery-Conscious Robot Tour Guide

Intro to Intelligent Robotics, Project 3: Jordan DeJarnett, Jesse Jennings, Kevin Li, Brad Darby

A TurtleBot 4 tour guide that visits landmark stops, shows commentary for each stop on a nearby computer, and plans its tour around its battery, ensuring it does not die mid-tour: it picks which stops and in what order, replans mid-tour if needed, and returns to its dock to charge between tours.

**Paradigm:** hybrid deliberative/reactive, organized as a three-tiered (3T) architecture.

## Packages

| Package | Layer | Contents |
| --- | --- | --- |
| `tour_guide_interfaces` | — | Custom messages and services (`Stop`, `StopArray`, `EstimateCost`, `PlanTour`) |
| `tour_guide_shared` | Planning | Reusable nodes: `stop_manager`, `energy_model`, `tour_planner`, `sim_battery` |
| `tour_guide` | Executive | `tour_executive`, `narration_display`, launch files, Gazebo world, `stops.yaml` |
| `p1_reactive` | Behavioral | Safety behaviors and arbiter from Projects 1 and 2 |

## Build

```bash
mkdir -p ~/tour_ws/src && cd ~/tour_ws/src
git clone https://github.com/JorDej1/tour-guide.git
cd ~/tour_ws
colcon build --symlink-install
source install/setup.bash
```

## Run

### Publish the configured tour stops

The stop manager loads the packaged sample `stops.yaml` by default and
publishes the complete list on `/tour/stops`:

```bash
ros2 run tour_guide_shared stop_manager
```

To use a different tour file, set the `stops_file` parameter:

```bash
ros2 run tour_guide_shared stop_manager --ros-args -p stops_file:=/path/to/stops.yaml
```

The stop-list publisher uses transient-local durability so subscribers can
receive the latest list even if they start after the manager.

### Estimate energy cost

The energy model serves `/estimate_cost` and logs battery/odometry samples to
`~/.ros/tour_guide/energy_samples.csv`. The packaged
`tour_guide_shared/config/energy_rates.yaml` values are demo defaults, not
calibrated TurtleBot measurements. Rates and estimates use battery percentage
points (0-100 scale); calibrate these values before relying on them for a real
robot.

Run the node directly:

```bash
ros2 run tour_guide_shared energy_model
```

In simulation, subscribe to the simulated battery topic:

```bash
ros2 run tour_guide_shared energy_model --ros-args -p battery_topic:=/sim_battery_state -p use_sim_time:=true
```

Request a cost estimate:

```bash
ros2 service call /estimate_cost tour_guide_interfaces/srv/EstimateCost "{distance_m: 3.0, duration_s: 20.0}"
```

The simulation and robot tour launch files start the energy model
automatically, using `/sim_battery_state` and `/battery_state`, respectively.

For a supervised short demo on the physical robot, opt in to an accelerated
simulated battery while keeping the real battery as a safety floor:

```bash
ros2 launch tour_guide tour_robot.launch.py use_sim_battery:=true
```

The simulated charge starts at 35% by default and drains from odometry and
elapsed time. The executive uses the lower of real and simulated charge, and
will not start if either reading is missing. The fake battery does not recharge
at the dock; reset it between demos with:

```bash
ros2 service call /sim_battery/reset std_srvs/srv/Trigger "{}"
```
