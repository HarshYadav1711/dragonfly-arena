# ROS 2 overhead of the four-node Kalman hunter, development seeds (not a test result)

2027-01-02T18:14:03, commit `b8f3bb1374748e370517e391daa40da7867a292a` with uncommitted files: ?? ros2_nodes.py, ?? ros2_overhead.py, ?? test_ros2.py. CPU (recorded by hand): Intel Core i5-10300H @ 2.50GHz. Power (recorded by hand): on mains, Windows Balanced plan. 8 logical CPUs, 7.7 GiB visible to WSL, Linux-6.18.33.2-microsoft-standard-WSL2-x86_64-with-glibc2.43, Python 3.14.4, numpy 2.3.5, ROS 2 lyrical, Fast DDS over shared memory.

5 scenarios x seeds [20000, 20001] x 1 simulated minute(s) x 3 repeat(s), one decision every 50 ms of wall time. Each run in fresh processes. Late decisions (the previous one ran past 50 ms): 0. In-process and ROS Kalman catches identical: yes.

## Latency per decision, ms

Median over repeats (lowest-highest repeat). End to end: simulator writes the observation to a pipe until it has read the action. Computing: time inside the controller's own code, summed over the nodes. Transport: end to end minus computing, decision by decision. The first decision of a run is left out.

| controller | end to end median | p95 | computing median | p95 | transport median | p95 |
|---|---|---|---|---|---|---|
| kalman-ros | 5.7092 (4.5877-6.3153) | 6.8562 (6.8506-6.9828) | 0.1313 (0.1242-0.1447) | 0.4595 (0.4587-0.4737) | 5.5257 (4.4386-6.1360) | 6.5577 (6.5127-6.7085) |
| kalman | 0.6097 (0.5981-0.7181) | 1.0785 (1.0453-1.1359) | 0.1223 (0.1220-0.1377) | 0.4497 (0.4248-0.4771) | 0.4615 (0.4506-0.5781) | 0.7327 (0.7052-0.7456) |
| dragonfly | 0.8586 (0.7701-0.9320) | 2.3267 (2.3090-2.4171) | 0.2949 (0.2680-0.3958) | 1.7036 (1.6926-1.7712) | 0.5284 (0.4358-0.5812) | 0.7377 (0.6818-0.7395) |

The in-process transport is the pipe alone. Every controller pays it, including kalman-ros, so the extra transport of ROS is the difference between the kalman-ros and kalman rows.

## Computing time per node, ms

| controller | process | median | p95 |
|---|---|---|---|
| kalman-ros | tracker | 0.0760 (0.0712-0.0850) | 0.3939 (0.3932-0.4051) |
| kalman-ros | prediction | 0.0259 (0.0224-0.0443) | 0.0495 (0.0491-0.0584) |
| kalman-ros | steering | 0.0145 (0.0126-0.0159) | 0.0267 (0.0266-0.0273) |
| kalman | host | 0.1223 (0.1220-0.1377) | 0.4497 (0.4248-0.4771) |
| dragonfly | host | 0.2949 (0.2680-0.3958) | 1.7036 (1.6926-1.7712) |

## CPU and memory

CPU in ms per second of wall time (10 = 1% of one core), all threads, startup left out; median over repeats (lowest-highest). Memory in MiB: the largest sample of a run, then the median over runs. **The RSS total counts shared memory (libraries, Fast DDS segments) once per process that maps it.** Private (USS) leaves shared pages out altogether. PSS divides each shared page among its users, so its total counts it once.

| controller | process | CPU ms/s | RSS | private (USS) | PSS |
|---|---|---|---|---|---|
| kalman-ros | bridge | 41.58 (40.41-46.55) | 72.7 | 37.1 | 43.9 |
| kalman-ros | tracker | 37.18 (36.14-41.41) | 72.8 | 37.1 | 43.9 |
| kalman-ros | prediction | 33.12 (31.87-37.31) | 72.8 | 37.1 | 44.0 |
| kalman-ros | steering | 32.56 (31.32-36.76) | 72.9 | 37.1 | 44.0 |
| kalman-ros | total | 144.44 (139.75-162.03) | 291.1 | 148.3 | 175.9 |
| kalman | host | 7.04 (6.82-8.06) | 28.1 | 14.3 | 18.4 |
| dragonfly | host | 13.26 (12.88-15.40) | 28.3 | 14.3 | 18.5 |

## Startup, ms from spawning the process

Created: imports done, controller or node built. Connected: its ROS links are matched (same as created without ROS). Total: all connected, and first action read by the simulator, from the first spawn. Median over runs.

| controller | process | created | connected | first action |
|---|---|---|---|---|
| kalman-ros | bridge | 522 | 615 |  |
| kalman-ros | tracker | 548 | 621 |  |
| kalman-ros | prediction | 533 | 627 |  |
| kalman-ros | steering | 527 | 616 |  |
| kalman-ros | total |  | 638 | 704 (max 738) |
| kalman | host | 67 | 67 |  |
| kalman | total |  | 67 | 120 (max 129) |
| dragonfly | host | 68 | 68 |  |
| dragonfly | total |  | 68 | 123 (max 255) |

## Catches/misses per run

All repeats merged; one value means every repeat agreed.

| scenario | seed | kalman-ros | kalman | dragonfly |
|---|---|---|---|---|
| 1 | 20000 | 1/2 | 1/2 | 3/1 |
| 1 | 20001 | 4/1 | 4/1 | 7/0 |
| 2 | 20000 | 7/0 | 7/0 | 6/0 |
| 2 | 20001 | 6/0 | 6/0 | 6/1 |
| 3 | 20000 | 5/0 | 5/0 | 5/1 |
| 3 | 20001 | 5/0 | 5/0 | 5/1 |
| 4 | 20000 | 10/0 | 10/0 | 6/0 |
| 4 | 20001 | 8/0 | 8/0 | 9/0 |
| 5 | 20000 | 3/2 | 3/2 | 4/1 |
| 5 | 20001 | 2/2 | 2/2 | 2/2 |

## How to read it

- The simulator and the meter are a separate process and are not counted.
- Every node and the in-process host import numpy through arena.py. The host does not import rclpy.
- Nodes are plain rclpy defaults (parameter services, rosout publisher), reliable QoS depth 10, single-threaded executor, Float64MultiArray messages.
- WSL2 is a virtual machine on one laptop. Clock speed and other programs were not controlled. Do not compare with the Windows numbers.
- Not measured: energy, power, kernel work not charged to these processes.

## Added after the run, by hand

Why computing times are far above the back-to-back figures: a separate check in the same WSL setup (scenario 2, seed
20000, 1 simulated minute, in-process host, each rate run twice) gave these median computing times per decision.

| controller | back to back, ms | at 20 Hz, ms |
|---|---|---|
| kalman | 0.019, 0.019 | 0.112, 0.100 |
| dragonfly | 0.048, 0.047 | 0.223, 0.215 |

So pacing alone raises computing time about 5 times. The likely reason is that the CPU idles between decisions (lower
clock, cold caches); that was not checked. CPU time in the table above is measured at 20 Hz and includes this effect.
