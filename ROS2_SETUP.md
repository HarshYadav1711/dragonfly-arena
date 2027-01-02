# ROS 2 setup on this laptop

Set up and checked on 2027-01-02. This file covers the setup check. The four comparison nodes are in `ros2_nodes.py`; `python ros2_overhead.py correctness` and `python ros2_overhead.py resources` run the comparison.

## Versions

| Part | Version |
|---|---|
| Windows | 11 Home Single Language, 10.0.26300 |
| WSL | 2.7.10.0, WSL2, kernel 6.18.33.2 |
| `.wslconfig` | `networkingMode=mirrored` (was already set, not changed) |
| Ubuntu | 26.04 LTS, disk in `D:\Ubuntu\WSL` |
| ROS 2 | Lyrical Luth (LTS until May 2031), `ros-lyrical-ros-base` 0.13.0-3resolute.20261216 |
| rclpy / std_msgs / rmw_fastrtps_cpp | 10.0.12 / 5.9.4 / 9.4.12 |
| ros2-apt-source | 1.3.0 |
| Python | 3.14.4 |
| numpy / psutil / pytest | 2.3.5 / 7.1.0 / 9.0.2 (Ubuntu packages) |
| scipy / pygame-ce | 1.18.1 / 2.5.9 (pip, in `~/arena-venv`) |

Disk use: `/opt/ros` 141 MB, `~/arena-venv` 187 MB. The WSL disk file grew from 3.79 GB to 5.24 GB, which includes the Ubuntu upgrade. Download sizes were not recorded.

Official instructions: [source of the Lyrical Ubuntu install page](https://github.com/ros2/ros2_documentation/blob/lyrical/source/Get-Started/Installation/Ubuntu-Install-Debs.rst). The locale and `universe` steps were skipped because both were already in place.

## Install

No Windows admin rights, restart or Windows setting change. In Ubuntu (`wsl -d Ubuntu-26.04`):

```bash
sudo apt update && sudo apt upgrade
sudo apt install curl python3-venv python3-numpy python3-psutil
curl -fL -o /tmp/ros2-apt-source.deb https://github.com/ros-infrastructure/ros-apt-source/releases/download/1.3.0/ros2-apt-source_1.3.0.resolute_all.deb
sudo dpkg -i /tmp/ros2-apt-source.deb
sudo apt update && sudo apt install ros-lyrical-ros-base

git clone "/mnt/d/Fun/Knull YC Spring Demo" ~/dragonfly-arena
python3 -m venv --system-site-packages ~/arena-venv
~/arena-venv/bin/pip install -r ~/dragonfly-arena/requirements.txt psutil
```

`psutil` is not listed in `requirements.txt` but `benchmark.py` and `endurance.py` need it.

## Every new shell

```bash
source /opt/ros/lyrical/setup.bash
source ~/arena-venv/bin/activate
export ROS_AUTOMATIC_DISCOVERY_RANGE=SYSTEM_DEFAULT
export FASTDDS_BUILTIN_TRANSPORTS=SHM
```

Use both exports. With the default transports and `LOCALHOST` or `SUBNET` discovery, a publisher and subscriber in two processes either did not find each other or delivered no messages. `FASTDDS_BUILTIN_TRANSPORTS=SHM` still failed with `LOCALHOST`, and `UDPv4` failed with `SYSTEM_DEFAULT`. Shared memory works, and so does an isolated loopback-only network (`unshare -rn`), which points to UDP over WSL's mirrored interfaces; the exact cause was not traced. Shared memory only also keeps ROS traffic on this machine. It will not reach other machines.

## Latency and memory

```bash
python "/mnt/d/Fun/Knull YC Spring Demo/ros2_pingpong.py"
```

Two processes, `std_msgs/Int32`, default QoS (reliable, depth 10), Fast DDS over shared memory, 20 Hz, 1000 round trips after 50 warm-up messages. Three runs:

| run | median ms | p95 ms | max ms |
|---|---|---|---|
| 1 | 2.184 | 2.788 | 3.809 |
| 2 | 2.008 | 2.746 | 3.077 |
| 3 | 1.185 | 2.766 | 3.472 |

The median moved between runs while p95 did not. The reason was not checked.

Memory at the end of each run: about 73 MiB resident per process (38 MiB private). Python with numpy and rclpy imported, before any node, is 46 MiB resident.

These round trips are larger than the controllers' own decision times (0.001 to 0.4 ms median), so a node comparison will be dominated by ROS transport unless the two are reported separately.

## Arena check

In `~/dragonfly-arena` at commit `5222def`, with the network limited to loopback:

```bash
unshare -rn bash -c 'ip link set lo up; python -m pytest -q'
unshare -rn bash -c 'ip link set lo up; python endurance.py --minutes 1 --seeds 2 --repeats 1'
```

- Tests: 147 passed, 4 warnings (system fonts not found by pygame, and a `sqrt` warning in `test_fit_flies.py`).
- Endurance: finished, written to `~/dragonfly-arena/results/endurance-20270102-144833/` (a new folder; development seeds 20000-20001). `endurance.py` only accepts seeds 20000-29999.

### Linux and Windows results differ

The same short run on Windows (Python 3.13.3, numpy 2.2.6) made the same number of decisions, but 6 of 50 controller and scenario cells had different per-seed catches or misses, all in `pn` and `chase`. For example, `chase` in scenario 3 caught 3 prey on Linux and 6 on Windows. The cause was not investigated. **Do not mix Windows and Linux numbers: measure every controller here.**

## Other things to know

- `SUMMARY.md` written under WSL has an empty CPU name and `on mains power: None`. Record both by hand. The CPU is an Intel i5-10300H.
- WSL's clock is on UTC, so result folder names are UTC.
- WSL sees 7.7 GiB of the 15.8 GiB RAM.
- One `wsl` call printed `Failed to start the systemd user session for 'harsh'`. The command still ran.
- All timings describe WSL2, a virtual machine, not native Linux.
