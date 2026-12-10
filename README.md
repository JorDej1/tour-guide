# Battery-Conscious Robot Tour Guide

Intro to Intelligent Robotics, Project 3: Jordan DeJarnett, Jesse Jennings, Kevin Li, Brad Darby

A TurtleBot 4 tour guide that visits landmark stops, shows commentary for each stop on a nearby computer, and plans its tour around its battery, ensuring it does not die mid-tour: it picks which stops and in what order, replans mid-tour if needed, and returns to its dock to charge between tours.

**Paradigm:** hybrid deliberative/reactive, organized as a three-tiered (3T) architecture.

## How it works

| Layer | Node | Job |
| --- | --- | --- |
| Planning | `stop_manager` | Loads the stops from YAML and publishes them on `/tour/stops` |
| Planning | `energy_model` | Predicts battery use of a leg: `alpha * distance + beta * time` (`/estimate_cost`) |
| Planning | `tour_planner` | Measures every leg with Nav2's planner, prices it with the energy model, and picks the highest-priority set of stops (and their order) that fits in *battery − reserve*, ending at the dock (`/tour_planner/plan_tour`) |
| Executive | `tour_executive` | Undocks, drives to each planned stop with Nav2, presents it, checks the battery after every stop (replans if it is draining faster than predicted, heads home at the reserve), then docks |
| Executive | `narration_display` | Commentary screen: current stop, narration, plan and battery, from `/tour/current_stop` and `/tour/status` |
| Behavioral | Nav2 + Create 3 | Path following, obstacle avoidance (controller and collision monitor), docking |

## Packages

| Package | Contents |
| --- | --- |
| `tour_guide_interfaces` | Messages and services: `Stop`, `StopArray`, `EstimateCost`, `PlanTour` |
| `tour_guide_shared` | `stop_manager`, `energy_model`, `tour_planner`, `sim_battery`; the B4 stops (`config/stops.yaml`) |
| `tour_guide` | `tour_executive`, `narration_display`, launch files, the REPF B4 map and its Gazebo world, executive configs, `scripts/run_robot_tour.sh`, `scripts/fix_lab_nav2.sh` |
| `p1_reactive` | Reactive behaviors from Projects 1 and 2 |

## Prerequisites

Ubuntu 24.04 with ROS 2 Jazzy, plus the TurtleBot 4 navigation and simulator packages
(the simulator brings Gazebo Harmonic):

```bash
sudo apt install ros-jazzy-turtlebot4-navigation ros-jazzy-turtlebot4-simulator ros-jazzy-irobot-create-nodes python3-tk
source /opt/ros/jazzy/setup.bash   # in every new terminal, or add it to ~/.bashrc
```

## Build

```bash
mkdir -p ~/tour_ws/src && cd ~/tour_ws/src
git clone https://github.com/JorDej1/tour-guide.git
cd ~/tour_ws
colcon build --symlink-install
source install/setup.bash
```

The commentary screen opens a window if Tk is installed (`sudo apt install python3-tk`);
without it, it draws the same screen in the terminal.

## Live demo on the TurtleBot 4 (REPF B4)

Steps on the REPF B4 lab computers (as in the course guide "How to Connect to the OU
TurtleBots 4"); `<robot>` is the name printed on the robot:

1. Put the robot on the dock against the wall between Lab entrance and the TurtleBot Nesting
   Site (the dock pose `dock_x`, `dock_y`, `dock_yaw_deg` in
   `tour_guide/config/executive_robot.yaml`).
2. Check that the robot is up (password `student`). `ros2 topic list` must show `/scan`, `/tf`
   and `/odom`; if it does not, run `turtlebot4-daemon-restart` and list again.

   ```bash
   ssh student@<robot>.cs.nor.ou.edu
   ros2 topic list
   exit
   ```

3. On the lab computer, clone and build the workspace (see Build) if it is not there yet. In
   the terminal you will run the demo from, run `robot-setup.sh`, enter the robot's name and
   run the lines it prints.
4. Run the demo from that terminal:

   ```bash
   bash ~/tour_ws/src/tour-guide/tour_guide/scripts/run_robot_tour.sh use_sim_battery:=true sim_battery_start_percentage:=1.0
   ```

The script starts a local discovery server for the nodes on this computer and the robot's
LiDAR, then localization on the B4 map, Nav2, the tour nodes and the commentary screen, and
prints the tour's progress. If it says this computer's Nav2 install is broken (some lab
computers have a partly updated ROS install), run
`bash ~/tour_ws/src/tour-guide/tour_guide/scripts/fix_lab_nav2.sh` once and start again. If it
stops with "Nav2 did not come up", run it again.

After the tour the screen stays up; press Ctrl+C to shut everything down. Ctrl+C during a
tour stops the robot where it is. Logs go to `~/tour_logs/<date-time>/`.

The demo uses a simulated battery so a five-minute tour can show battery decisions. The
executive acts on the lower of the real and simulated charge, so the real battery is still
a safety floor. The simulated battery drains at the demo rates in
`tour_guide/config/energy_rates_demo.yaml` (0.6 %/m, 0.1 %/s), which the energy model also
predicts with. Each run of the script starts it fresh.

| Scenario | Arguments | What it shows |
| --- | --- | --- |
| Full tour | `use_sim_battery:=true sim_battery_start_percentage:=1.0` | All 7 B4 stops, then docks with about half the charge left |
| Low battery | `use_sim_battery:=true sim_battery_start_percentage:=0.5` | Plans only the stops it can afford (about 3) and skips the far end of the room |
| Faster drain than predicted | `use_sim_battery:=true sim_battery_start_percentage:=0.8 sim_drain_per_meter:=0.012` | Battery falls behind the plan, so the executive replans mid-tour and drops stops |

To start the pieces by hand instead, use three terminals:

```bash
ros2 launch turtlebot4_navigation localization.launch.py map:=$(ros2 pkg prefix tour_guide)/share/tour_guide/maps/REPF_B4.yaml
ros2 launch turtlebot4_navigation nav2.launch.py
ros2 launch tour_guide tour_robot.launch.py use_sim_battery:=true
```

The dock pose (`dock_x`, `dock_y`, `dock_yaw_deg`) and battery settings are in
`tour_guide/config/executive_robot.yaml`; the stops are in
`tour_guide_shared/config/stops.yaml`.

## Simulation (Gazebo warehouse)

```bash
ros2 launch turtlebot4_gz_bringup turtlebot4_gz.launch.py nav2:=false slam:=false localization:=true rviz:=true
ros2 launch turtlebot4_navigation nav2.launch.py use_sim_time:=true
ros2 launch tour_guide tour_sim.launch.py use_display:=true
```

Start the third terminal while Nav2 is still waiting for the map frame; the executive sets
the robot's initial pose. The simulated battery drains 2 %/m and 0.1 %/s by default; change
it with `sim_battery_start`, `sim_drain_per_meter` and `sim_drain_per_second`. Set
`use_planner: false` in `tour_guide/config/executive_sim.yaml` to visit the stops in file
order instead (the baseline in our experiments).

## Simulation of REPF B4 (Gazebo)

A rehearsal of the live demo without the robot: `worlds/repf_b4.sdf` is a Gazebo world built
from the B4 map (walls and desks as blocks), so localization runs on the real B4 map and the
robot uses the real B4 stops and dock pose. Each in its own terminal:

```bash
ros2 launch tour_guide b4_sim.launch.py
ros2 launch turtlebot4_navigation nav2.launch.py use_sim_time:=true
ros2 launch tour_guide tour_b4_sim.launch.py
```

Start the third terminal while Nav2 is still waiting for the map frame. The robot undocks,
plans all 7 stops (about 52 % predicted battery), visits them and docks; the commentary screen
opens with it. `sim_battery_start:=0.5` shows a shortened tour, and `sim_drain_per_meter:=0.010`
a battery that drains faster than predicted.

To rehearse the live-demo script itself, let Gazebo stand in for the robot and run the demo
command with `use_sim_time:=true` added:

```bash
ros2 launch tour_guide b4_sim.launch.py localization:=false
bash ~/tour_ws/src/tour-guide/tour_guide/scripts/run_robot_tour.sh use_sim_time:=true use_sim_battery:=true sim_battery_start_percentage:=1.0
```

If the B4 map changes, regenerate the world
(from the repository root):

```bash
python3 tour_guide/scripts/make_world_from_map.py tour_guide/maps/REPF_B4.yaml \
    tour_guide/worlds/repf_b4.sdf --world-name repf_b4 --clear -6.39 -2.614 23.6
```

## Configuration

Executive parameters (`tour_guide/config/executive_*.yaml`):

| Parameter | Default | Meaning |
| --- | --- | --- |
| `budget_type` | `battery` | `battery`, `time` or `none` (visit every stop) |
| `reserve_pct` | 20 | Battery kept in reserve: never planned for, and the tour ends early if it is reached |
| `replan_margin_pct` | 3 | Replan when the battery is this far below the plan's prediction |
| `dock_x`, `dock_y`, `dock_yaw_deg` | | The docked robot's pose on the map |
| `battery_topic`, `use_sim_battery` | | Real battery topic; whether to also use `/sim_battery_state` |

Stops file (`stops.yaml`):

```yaml
stops:
  - name: "Lab entrance"        # unique
    x: -7.59                    # map coordinates of where the robot stands
    y: -6.54
    yaw: -1.154                 # radians, facing the landmark
    priority: 3                 # higher = more important to keep when the battery is short
    stop_time_seconds: 10.0     # how long to stay for the narration (optional)
    narration: "Welcome to the turtlebot lab inside of REPF B4."
    order: ""                   # optional: "first" or "last"
```

## Energy model

The energy model serves `/estimate_cost` and logs battery/odometry samples to
`~/.ros/tour_guide/energy_samples.csv`. The packaged
`tour_guide_shared/config/energy_rates.yaml` values match the Gazebo simulated battery and
are not calibrated TurtleBot measurements; rates and estimates use battery percentage points
(0-100 scale). Calibrate them from the logged samples before relying on them with the real
battery.

```bash
ros2 run tour_guide_shared energy_model --ros-args -p battery_topic:=/sim_battery_state -p use_sim_time:=true
ros2 service call /estimate_cost tour_guide_interfaces/srv/EstimateCost "{distance_m: 3.0, duration_s: 20.0}"
```

The stop manager can also be run on its own; it publishes the list with transient-local
durability, so late subscribers still receive it:

```bash
ros2 run tour_guide_shared stop_manager --ros-args -p stops_file:=/path/to/stops.yaml
```

## Tests

```bash
cd ~/tour_ws && colcon test --packages-select tour_guide tour_guide_shared && colcon test-result --verbose
```
