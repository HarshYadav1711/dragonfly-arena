"""ROS 2 setup check: round-trip latency and memory of two Python processes. Needs a sourced ROS 2.

python ros2_pingpong.py     (environment variables: see ROS2_SETUP.md)

This process publishes on /ping; a child process subscribes and publishes the number back on /pong.
"""

import subprocess
import sys
import time

import numpy as np
import psutil
import rclpy
from std_msgs.msg import Int32

HZ = 20  # the arena's fastest decision rate
WARMUP, COUNT = 50, 1000
MIB = 2**20


def memory(pid=None):
    info = psutil.Process(pid).memory_full_info()
    return f"RSS {info.rss / MIB:.1f} MiB, private (USS) {info.uss / MIB:.1f} MiB"


def echo():
    rclpy.init()
    node = rclpy.create_node("echo")
    pong = node.create_publisher(Int32, "pong", 10)
    node.create_subscription(Int32, "ping", pong.publish, 10)
    try:
        rclpy.spin(node)
    except rclpy.executors.ExternalShutdownException:
        pass  # the parent's terminate()


def main():
    child = subprocess.Popen([sys.executable, __file__, "echo"])
    try:
        rclpy.init()
        node = rclpy.create_node("ping")
        ping = node.create_publisher(Int32, "ping", 10)
        back = []
        node.create_subscription(Int32, "pong", lambda m: back.append((m.data, time.perf_counter())), 10)
        deadline = time.monotonic() + 30
        while not (ping.get_subscription_count() and node.count_publishers("pong")):
            assert child.poll() is None and time.monotonic() < deadline, "echo process not discovered"
            rclpy.spin_once(node, timeout_sec=0.1)
        time.sleep(1)  # the echo side's publisher has to find this subscription too

        times = []
        due = time.perf_counter()
        for number in range(WARMUP + COUNT):
            time.sleep(max(0.0, due - time.perf_counter()))
            due += 1 / HZ
            back.clear()
            start = time.perf_counter()
            ping.publish(Int32(data=number))
            while not (back and back[-1][0] == number):
                rclpy.spin_once(node, timeout_sec=1.0)
                assert time.perf_counter() - start < 2, f"no reply to message {number}"
            if number >= WARMUP:
                times.append(1000 * (back[-1][1] - start))

        print(f"{COUNT} round trips at {HZ} Hz: median {np.median(times):.3f} ms, "
              f"p95 {np.percentile(times, 95):.3f} ms, max {max(times):.3f} ms")
        print(f"ping pid {psutil.Process().pid}: {memory()}")
        print(f"echo pid {child.pid}: {memory(child.pid)}")
    finally:
        child.terminate()
        child.wait(timeout=10)
        rclpy.try_shutdown()


if __name__ == "__main__":
    echo() if sys.argv[1:] == ["echo"] else main()
