# MultiAgent_Traffic_Simulation

MCS dissertation on multi-agent negotiation for traffic signals.

The runner accepts a SUMO configuration and discovers its vehicles and traffic
lights through TraCI. Separate vehicle observations feed a shared LangGraph
workflow. One central signal graph evaluates emergency vehicle requests across
the network. The runner owns simulation time and checks for priority requests
each step. For a red movement, it runs yellow and all-red clearance, then gives
the requested movement green. It restores the interrupted program after the
ambulance clears the junction. If the movement was already green, it keeps
that green and resumes the remaining scheduled time or advances to its normal
successor when the time has elapsed.

## Setup

Install SUMO and make `sumo` available on PATH. From the repository root in
PowerShell, use your existing virtual environment or create one:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run a scenario

```powershell
.\.venv\Scripts\python.exe main.py --config .\sumo_scenarios\Agentic_Intersection.sumocfg --controller fixed --output .\runs\fixed-42
.\.venv\Scripts\python.exe main.py --config .\sumo_scenarios\Agentic_Intersection.sumocfg --controller rule --output .\runs\rule-42
```

Use any compatible `.sumocfg`. Keep its referenced scenario inputs in place.
Use `--gui --delay 250` to watch a run with a 250 ms delay per simulation step.
Use `--help` to see the seed, horizon, request
distance, and observation log interval options. Choose a new output
directory for each run. Each directory contains `events.jsonl` with run
settings, signal and queue snapshots, and preemption stages, plus `trips.xml`
with SUMO trip information including unfinished trips.

## OpenAI controller

Fixed-time and rule-based runs require no API key. Rule mode serves the nearest
ambulance first. OpenAI mode uses the model to rank competing ambulance requests
for different movements at the same idle signal. A single movement is served
without a model call. To select OpenAI mode, create a project key at
[OpenAI API keys](https://platform.openai.com/api-keys).
Copy `.env.example` to `.env` in the repository root, then fill in
`OPENAI_API_KEY` and `OPENAI_MODEL` with your key and an available
tool-capable model ID. Git ignores `.env`. LangSmith is optional.

```powershell
.\.venv\Scripts\python.exe main.py --config .\sumo_scenarios\Agentic_Intersection.sumocfg --controller openai --output .\runs\openai-42
```

Use matched scenario inputs, seeds, and horizons when comparing controllers.
Compare emergency and general traffic separately using trip time, waiting time,
throughput, and unfinished trips. Repeat model-backed runs to measure decision
variability.
