#!/usr/bin/env bash
# Run one tour on the real TurtleBot 4 in REPF B4, from the laptop next to it.
# Same startup as Project 2: localization on the B4 map, then Nav2, then the tour nodes
# (stop_manager, energy_model, tour_planner, tour_executive, narration_display).
#
# Before running: robot on its dock and powered up, laptop on the robot's network with
# the same ROS_DOMAIN_ID as in Project 2.
#
# Usage:  run_robot_tour.sh [tour_robot.launch.py arguments]
#   e.g.  run_robot_tour.sh use_sim_battery:=true sim_battery_start_percentage:=0.6
# Rehearsal without the robot: start `ros2 launch tour_guide b4_sim.launch.py localization:=false`
# first, and add use_sim_time:=true here.
# Ctrl+C stops everything; after the tour it keeps running (screen up) until Ctrl+C.
# Logs go to ~/tour_logs/<date-time>/.
set -u

LOGDIR="$HOME/tour_logs/$(date +%Y%m%d-%H%M%S)"
WS="$HOME/tour_ws"
LOCALIZATION_TIMEOUT=120   # wall seconds
NAV2_TIMEOUT=240
TOUR_TIMEOUT=3600

set +u   # the ROS setup scripts read unset variables
# shellcheck disable=SC1091
source /opt/ros/jazzy/setup.bash
# shellcheck disable=SC1091
source "$WS/install/setup.bash"
set -u
export PYTHONUNBUFFERED=1
# Use UDP only: killed processes leave Fast DDS shared-memory files behind, and those
# break discovery between nodes on later runs.
export FASTDDS_BUILTIN_TRANSPORTS=UDPv4
mkdir -p "$LOGDIR"
LOC_LOG="$LOGDIR/localization.log" NAV_LOG="$LOGDIR/nav2.log" TOUR_LOG="$LOGDIR/tour.log"
LOC="" NAV="" TOUR=""
MAP="$(ros2 pkg prefix tour_guide)/share/tour_guide/maps/REPF_B4.yaml"
SIM_TIME=false
for arg in "$@"; do [ "$arg" = "use_sim_time:=true" ] && SIM_TIME=true; done

say() { echo "[$(date +%H:%M:%S)] $*"; }
alive() { [ -n "$1" ] && kill -0 "$1" 2>/dev/null; }

stop_group() {  # Ctrl+C a launch (its own session) and everything it started
    local pid="$1" sig
    [ -n "$pid" ] || return 0
    for sig in INT TERM KILL; do
        kill -"$sig" -- "-$pid" 2>/dev/null || return 0
        for _ in $(seq 1 15); do
            kill -0 "$pid" 2>/dev/null || { wait "$pid" 2>/dev/null; return 0; }
            sleep 1
        done
    done
}

stop_all() { stop_group "$TOUR"; stop_group "$NAV"; stop_group "$LOC"; LOC="" NAV="" TOUR=""; }

clean_dds() {  # killed processes leave shared-memory files that break ROS discovery
    ros2 daemon stop >/dev/null 2>&1
    fastdds shm clean >/dev/null 2>&1 || true
}

trap 'say "stopping everything (the robot stops where it is)"; stop_all; trap - INT; kill -INT $$' INT
trap 'say "stopping everything"; stop_all; exit 143' TERM

wait_for() {  # wait_for <log> <pattern> <timeout_s> <pid>
    local log="$1" pattern="$2" deadline=$((SECONDS + $3)) pid="$4"
    while [ $SECONDS -lt $deadline ]; do
        grep -q -- "$pattern" "$log" 2>/dev/null && return 0
        alive "$pid" || return 1
        sleep 2
    done
    return 1
}

[ -f "$MAP" ] || { echo "B4 map not found at $MAP; rebuild tour_guide"; exit 1; }
clean_dds

say "looking for the robot (ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-0})"
battery="$(timeout 20 ros2 topic echo --once /battery_state --field percentage 2>/dev/null | head -1)"
if [ -z "$battery" ]; then
    say "can't see the robot's /battery_state. Check that it is on, that this laptop is on"
    say "its network, and that ROS_DOMAIN_ID matches the robot (as in Project 2)."
    exit 1
fi
say "robot found; real battery at $(awk -v b="$battery" 'BEGIN { printf "%.0f", b * 100 }') %"

say "starting localization on the B4 map (log: $LOC_LOG)"
setsid ros2 launch turtlebot4_navigation localization.launch.py map:="$MAP" \
    use_sim_time:="$SIM_TIME" > "$LOC_LOG" 2>&1 < /dev/null &
LOC=$!
if ! wait_for "$LOC_LOG" "Managed nodes are active" $LOCALIZATION_TIMEOUT "$LOC"; then
    say "localization did not start; see $LOC_LOG"; stop_all; exit 1
fi

say "starting Nav2 and the tour nodes"
setsid ros2 launch turtlebot4_navigation nav2.launch.py use_sim_time:="$SIM_TIME" > "$NAV_LOG" 2>&1 < /dev/null &
NAV=$!
sleep 5
setsid ros2 launch tour_guide tour_robot.launch.py "$@" > "$TOUR_LOG" 2>&1 < /dev/null &
TOUR=$!
if ! wait_for "$TOUR_LOG" "Nav2 is ready for use" $NAV2_TIMEOUT "$TOUR"; then
    say "Nav2 did not come up; see $NAV_LOG. Run this script again."
    stop_all; clean_dds; exit 1
fi

say "tour running; progress below (Ctrl+C stops the robot where it is)"
last=""
deadline=$((SECONDS + TOUR_TIMEOUT))
while [ $SECONDS -lt $deadline ]; do
    grep -q "tour_executive-[0-9]*\]: process has" "$TOUR_LOG" && break
    line="$(grep "\[tour_executive\]" "$TOUR_LOG" | grep -v "Initial Pose\|initial pose\|amcl_pose" \
        | tail -1 | sed 's/.*\[tour_executive\]: //')"
    if [ -n "$line" ] && [ "$line" != "$last" ]; then say "$line"; last="$line"; fi
    sleep 2
done

grep -E "tour finished|ending the tour" "$TOUR_LOG" | sed 's/.*\]: /  /'
say "tour over. The screen stays up; press Ctrl+C to shut everything down (logs in $LOGDIR)"
while true; do sleep 5; done
