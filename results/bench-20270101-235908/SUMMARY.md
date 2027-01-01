# Controller benchmark, development seeds (not a test result: these seeds were used for tuning)

2027-01-01T23:59:08, commit `8c96fb8d6233479dc20d04b0a3ba28e060dca89e` with uncommitted changes. Intel64 Family 6 Model 165 Stepping 2, GenuineIntel, 8 logical CPUs, 15.8 GiB RAM, Windows-11-10.0.26300-SP0, Python 3.13.3, numpy 2.2.6, on mains power: True. Parameters v2r2. Controllers ran one at a time, each in a fresh process.

Seeds 0-199, all 5 scenarios; the LLM ran on seeds 0-1 only. Compare it in the last column.

| controller | decisions/s | decisions | median ms | p95 ms | CPU ms/decision | peak memory MiB | parameters | size bytes | capture, all its seeds | capture, LLM's seeds |
|---|---|---|---|---|---|---|---|---|---|---|
| dragonfly | 20 | 223079 | 0.0482 | 0.3578 | 0.0979 | 45 | 18 | 325 | 79.6% (796/1000) | 80.0% (8/10) |
| kalman | 20 | 228285 | 0.0195 | 0.0996 | 0.0261 | 45 | 12 | 211 | 80.5% (805/1000) | 80.0% (8/10) |
| pn | 20 | 244907 | 0.0141 | 0.1464 | 0.0352 | 45 | 12 | 211 | 74.7% (747/1000) | 60.0% (6/10) |
| chase | 20 | 252382 | 0.003 | 0.0044 | 0.0014 | 45 | 4 | 67 | 72.0% (720/1000) | 80.0% (8/10) |
| pursuit | 20 | 269348 | 0.0024 | 0.0039 | 0.0013 | 45 | 0 | 0 | 63.5% (635/1000) | 60.0% (6/10) |
| dragonfly@2hz | 2 | 32961 | 0.0398 | 0.1858 | 0.0498 | 42 | 18 | 323 | 38.8% (388/1000) | 50.0% (5/10) |
| kalman@2hz | 2 | 32952 | 0.0226 | 0.1094 | 0.0313 | 42 | 12 | 207 | 39.6% (396/1000) | 20.0% (2/10) |
| pn@2hz | 2 | 33360 | 0.0154 | 0.1083 | 0.0309 | 42 | 12 | 204 | 38.3% (383/1000) | 30.0% (3/10) |
| chase@2hz | 2 | 32683 | 0.0036 | 0.0055 | 0.0019 | 42 | 4 | 66 | 39.2% (392/1000) | 40.0% (4/10) |
| pursuit@2hz | 2 | 34161 | 0.0031 | 0.0046 | 0.0014 | 42 | 0 | 0 | 33.1% (331/1000) | 40.0% (4/10) |
| llm (llama3.2:3b), direction gate FAILED* | 2 | 390 | 1858 | 3436 | client 151.04 + server 6522 | client 45 + server 5631 | 3,212,749,888 | 2,019,393,189 | 10.0% (1/10) | 10.0% (1/10) |

\* **Direction gate: FAILED: 20/40 on the practice states (pass mark 32), turned left in 38; final states never run; recorded before this benchmark and not rerun on its Ollama version.** The model is not a qualified opponent; its capture rate says nothing good or bad about language models in general.

LLM: Ollama 0.40.26, digest `a80c4f17acd5`, 3.2B Q4_K_M. 390 calls, 0 invalid, 0 timeouts. Loaded model 2798 MiB, of which 2231 MiB in GPU memory. Sum of each server process's own peak: 5645 MiB. 

## Capture rate per scenario

| controller | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| dragonfly | 81.0% (162/200) | 91.0% (182/200) | 90.5% (181/200) | 100.0% (200/200) | 35.5% (71/200) |
| kalman | 74.0% (148/200) | 88.0% (176/200) | 78.5% (157/200) | 93.5% (187/200) | 68.5% (137/200) |
| pn | 75.0% (150/200) | 85.0% (170/200) | 85.5% (171/200) | 50.5% (101/200) | 77.5% (155/200) |
| chase | 77.5% (155/200) | 84.5% (169/200) | 84.0% (168/200) | 85.5% (171/200) | 28.5% (57/200) |
| pursuit | 66.0% (132/200) | 78.5% (157/200) | 72.0% (144/200) | 70.5% (141/200) | 30.5% (61/200) |
| dragonfly@2hz | 48.5% (97/200) | 54.5% (109/200) | 48.5% (97/200) | 24.0% (48/200) | 18.5% (37/200) |
| kalman@2hz | 47.5% (95/200) | 52.0% (104/200) | 46.0% (92/200) | 29.5% (59/200) | 23.0% (46/200) |
| pn@2hz | 53.5% (107/200) | 52.5% (105/200) | 45.5% (91/200) | 27.0% (54/200) | 13.0% (26/200) |
| chase@2hz | 46.5% (93/200) | 52.0% (104/200) | 52.5% (105/200) | 25.5% (51/200) | 19.5% (39/200) |
| pursuit@2hz | 47.5% (95/200) | 49.0% (98/200) | 46.5% (93/200) | 8.5% (17/200) | 14.0% (28/200) |
| llm | 0.0% (0/2) | 50.0% (1/2) | 0.0% (0/2) | 0.0% (0/2) | 0.0% (0/2) |

## How to read it

- Time is the wall clock of one act() call that makes a decision; held steps are not counted.
- CPU time, classical controllers: the recorded observations replayed through the controller alone. LLM client: process CPU around each call, in 15.6 ms ticks, so rough. LLM server: CPU time of the Ollama server and runner processes over the episodes (all cores summed, model loading excluded).
- Peak memory is peak resident set (working set) of a whole process, including the interpreter, numpy and the simulator, so differences between classical controllers are small next to that floor. rss_before_controller in raw_*.json gives the floor. The server figure is the largest sum seen when polling every 0.2 s, from loading the model to the last episode; shared pages may count twice.
- Size is the tuned parameters as JSON for classical controllers (code not included) and the model files on disk for the LLM.

## Not measured

- **Energy and power:** not measured. No calibrated meter, and Windows gives no per-process energy figure here. CPU time is not a substitute for it.
- **GPU time and utilisation:** not measured. Only the model bytes Ollama reports as held in GPU memory are shown; GPU memory is not in the RSS figures.
- The Ollama tray app, and CPU spent by the operating system on the model's behalf outside these processes, are not counted.
- One run on one laptop: no repeats, so no spread between runs. Clock speed and other programs were not controlled (system_cpu_percent_before in raw_*.json).
