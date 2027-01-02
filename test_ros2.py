"""The four ROS 2 nodes must act exactly like the in-process Kalman controller. Skipped without ROS 2."""

import pytest

pytest.importorskip("rclpy")

import ros2_overhead  # noqa: E402


@pytest.mark.parametrize("scenario", [2, 5])
def test_ros_nodes_match_the_in_process_kalman(scenario):
    (turns, result), (ros_turns, ros_result) = ros2_overhead.compare(scenario, 20000, 1200)
    assert result["catches"] + result["misses"] > 0  # so a reset went through the nodes
    assert len(turns) == 1200
    assert ros_turns == turns  # exactly: float64 messages carry every bit
    assert ros_result == result
