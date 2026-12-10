#!/usr/bin/env bash
# One-time fix for REPF B4 lab computers whose ROS install is partly updated: Nav2's
# lifecycle_manager fails with "symbol lookup error ... diagnostic_updater", so localization
# and Nav2 never activate. Builds the installed Nav2 version of nav2_lifecycle_manager from
# source into ~/tour_ws against this computer's libraries. Needs no sudo; run it once per
# computer (home folders are not shared between the lab computers).
set -eu
WS="$HOME/tour_ws"

set +u   # the ROS setup scripts read unset variables
# shellcheck disable=SC1091
source /opt/ros/jazzy/setup.bash
set -u

broken() {
    timeout 10 ros2 run nav2_lifecycle_manager lifecycle_manager 2>&1 | grep -q "symbol lookup error"
}

if ! broken; then
    echo "Nav2's lifecycle manager works on this computer; nothing to fix."
    exit 0
fi

version="$(dpkg-query -W -f='${Version}' ros-jazzy-nav2-lifecycle-manager | cut -d- -f1)"
echo "Installed Nav2 is $version; building its lifecycle manager in $WS"
mkdir -p "$WS/src"
cd "$WS/src"
[ -d navigation2 ] || git clone --depth 1 -b "$version" https://github.com/ros-navigation/navigation2.git
rm -f navigation2/COLCON_IGNORE
for dir in navigation2/*/; do
    [ "$(basename "$dir")" = nav2_lifecycle_manager ] || touch "$dir/COLCON_IGNORE"
done

cd "$WS"
colcon build --symlink-install --packages-select nav2_lifecycle_manager --cmake-args -DBUILD_TESTING=OFF
touch "$WS/src/navigation2/COLCON_IGNORE"   # later workspace builds leave it as built

set +u
# shellcheck disable=SC1091
source "$WS/install/setup.bash"
set -u
if broken; then
    echo "Still broken. Someone with sudo needs to run 'sudo apt upgrade' on this computer."
    exit 1
fi
echo "Fixed: Nav2's lifecycle manager now runs from $WS."
