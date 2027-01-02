"""The measured processes of ros2_overhead.py: four ROS 2 nodes, or one in-process controller.

python ros2_nodes.py bridge|tracker|prediction|steering     one node of the Kalman hunter
python ros2_nodes.py host module:factory                    the controller in one process, no ROS

The bridge and the host talk to the simulator through stdin/stdout: a frame is a uint32 count and
that many float64. In: [new prey, x, y, heading, dot x, dot y, ...]. Out: [turn].

Between nodes, one Float64MultiArray each per decision:
  obs     the frame as it came in
  target  [x, y, heading] + [target x, y, vx, vy], or nothing more without a target
  aim     [x, y, heading] + [aim x, y], or nothing more
  action  [turn]

Status goes to stderr: "@ready <created> <connected>" (time.monotonic) and, at exit,
"@compute [seconds per decision]", the time in the controller's own code only.
"""

import importlib
import json
import struct
import sys
import time
from array import array

compute = array("d")


def status(*words):
    print(*words, file=sys.stderr, flush=True)


def read_frames():
    stream = sys.stdin.buffer
    while head := stream.read(4):
        count = struct.unpack("<I", head)[0]
        yield struct.unpack(f"<{count}d", stream.read(8 * count))


def write_frame(values):
    sys.stdout.buffer.write(struct.pack(f"<I{len(values)}d", len(values), *values))
    sys.stdout.buffer.flush()


def observation(values):
    from arena import Observation

    x, y, heading = values[:3]
    return Observation(x, y, heading, tuple(zip(values[3::2], values[4::2])))


def host(spec):
    module, _, factory = spec.partition(":")
    agent = getattr(importlib.import_module(module), factory)()
    created = time.monotonic()
    status("@ready", created, created)
    for frame in read_frames():
        if frame[0]:
            agent.reset(0)  # neither controller uses the seed
        obs = observation(frame[1:])
        start = time.perf_counter()
        turn = agent.act(obs)
        compute.append(time.perf_counter() - start)
        write_frame([turn])


def tracker_stage(send):
    from baselines import KalmanAgent

    agent = KalmanAgent()

    def on_obs(values):
        if values[0]:
            agent.reset(0)
        obs = observation(values[1:])
        start = time.perf_counter()
        hunter = (obs.x, obs.y)
        agent.tracker.update(obs.dots, hunter)
        target = agent.tracker.target(hunter)
        compute.append(time.perf_counter() - start)
        send([obs.x, obs.y, obs.heading]
             + ([] if target is None else [target.x, target.y, target.vx, target.vy]))

    return on_obs


def prediction_stage(send):
    from baselines import KalmanAgent, intercept_point

    lead = KalmanAgent().p["lead"]

    def on_target(values):
        pose, target = list(values[:3]), values[3:]
        start = time.perf_counter()
        aim = intercept_point(pose[:2], target[:2], target[2:], lead) if target else ()
        compute.append(time.perf_counter() - start)
        send(pose + list(aim))

    return on_target


def steering_stage(send):
    from arena import Observation
    from baselines import KalmanAgent, _bearing_error, _clip, _search

    gain = KalmanAgent().p["gain"]

    def on_aim(values):
        obs, aim = Observation(*values[:3], ()), values[3:]
        start = time.perf_counter()
        turn = _clip(gain * _bearing_error(obs, aim)) if aim else _search(obs)
        compute.append(time.perf_counter() - start)
        send([turn])

    return on_aim


STAGES = {"tracker": ("obs", "target", tracker_stage), "prediction": ("target", "aim", prediction_stage),
          "steering": ("aim", "action", steering_stage)}


def node(name):
    import rclpy
    from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
    from std_msgs.msg import Float64MultiArray

    rclpy.init()
    this = rclpy.create_node(name)
    source, sink, stage = STAGES.get(name, ("action", "obs", None))
    publisher = this.create_publisher(Float64MultiArray, sink, 10)

    def send(values):
        publisher.publish(Float64MultiArray(data=values))

    reply = []
    callback = stage(send) if stage else reply.extend
    subscription = this.create_subscription(Float64MultiArray, source, lambda m: callback(m.data), 10)
    executor = SingleThreadedExecutor()
    executor.add_node(this)
    created, deadline = time.monotonic(), time.monotonic() + 30
    while not (publisher.get_subscription_count() and subscription.get_publisher_count()):
        assert time.monotonic() < deadline, f"{name}: peers not discovered"
        executor.spin_once(timeout_sec=0.005)
    status("@ready", created, time.monotonic())
    try:
        if stage:
            executor.spin()
        else:
            for frame in read_frames():
                send(frame)
                deadline = time.monotonic() + 5
                while not reply:
                    executor.spin_once(timeout_sec=1.0)
                    assert time.monotonic() < deadline, "no action came back"
                write_frame(reply)
                reply.clear()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass  # the simulator's SIGINT


if __name__ == "__main__":
    try:
        host(sys.argv[2]) if sys.argv[1] == "host" else node(sys.argv[1])
    finally:
        status("@compute", json.dumps(compute.tolist()))
