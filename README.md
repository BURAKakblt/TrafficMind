# TrafficMind

**Adaptive Human-Centric Traffic Intelligence**

TrafficMind compares six traffic-signal controllers at a live SUMO intersection. It measures delay in people as well as vehicles, so a bus full of passengers counts differently from a car carrying one person.

[English](README.md) · [Türkçe](README_TR.md)

![TrafficMind live dashboard with passenger and vehicle delay metrics, signal phases and controller selection](docs/assets/release-dashboard.png)

![Python 3.12, Eclipse SUMO 1.29, PyTorch CPU, FastAPI REST and WebSocket, React and TypeScript](docs/assets/technology-badges.svg)

## Contents

- [Project overview](#project-overview) · [Application screenshots](#application-screenshots)
- [System architecture](#system-architecture) · [Technology stack](#technology-stack) · [Control algorithms](#traffic-control-algorithms)
- [RL architecture](#reinforcement-learning-architecture) · [Reward design](#human-centric-reward-design) · [Fairness](#fairness-mechanism) · [Emergency priority](#emergency-vehicle-priority)
- [V1 and V2](#trafficmind-v1-and-v2) · [Training](#training-and-optimization) · [Methodology](#experimental-methodology) · [Results](#performance-results) · [Statistics](#statistical-evaluation)
- [Installation](#installation) · [Quick start](#quick-start) · [Project structure](#project-structure) · [Testing](#testing) · [Reproducibility](#reproducibility)
- [Limitations](#limitations) · [Future work](#future-work) · [Contributors](#contributors) · [Documentation](#documentation)

## Project Overview

### Problem Statement

Vehicle counts hide occupancy. Thirty seconds at a red light delays the rider in one car by 30 person-seconds and the 40 people on a bus by 1,200 person-seconds. A passenger-weighted objective can improve total person delay while worsening waits for some individual vehicles.

### Our Approach

Run fixed, rule-based and reinforcement-learning controllers on matched traffic demand. Compare in-network person delay, delay including blocked entry, vehicle tail waits and throughput. **Human-Centric DQN V1 is the recommended controller. Residual RL V2 is a research candidate.**

### Key Features

- Live intersection with vehicle types, signal phases, playback and a full-screen view.
- AI Decision Monitor showing the DQN proposal, the request sent to the signal layer and runtime interventions. The Residual view also shows strategy and recent changes.
- Shared ambulance-priority and safe signal transitions. Read-only experiment dashboards with filters and data downloads.
- Interactive reward demonstration and two released CPU model packages for local inference.

## Application Screenshots

Real Chrome captures of the Turkish interface connected to FastAPI and SUMO.

| Full-screen intersection | Cars and buses in a transit-heavy scenario |
| --- | --- |
| [![Full-screen SUMO intersection showing lane and signal states](docs/assets/light-fullscreen.png)](docs/assets/light-fullscreen.png) | [![Live public transport scenario with cars and buses](docs/assets/release-transit.png)](docs/assets/release-transit.png) |
| **Ambulance priority** | **AI Decision Monitor** |
| [![Ambulance highlighted during a priority phase](docs/assets/light-ambulance.png)](docs/assets/light-ambulance.png) | [![V1 monitor showing the agent suggestion, requested action and safety response](docs/assets/release-decision.png)](docs/assets/release-decision.png) |
| **Residual RL hybrid decisions** | **Filtered algorithm comparison** |
| [![Residual decision panel with strategy and reasons](docs/assets/release-residual.png)](docs/assets/release-residual.png) | [![Independent panel filtered by scenario, seed and vehicle P95](docs/assets/v2-filtered.png)](docs/assets/v2-filtered.png) |
| **Historical V1 results** | **Interactive reward example** |
| [![Historical V1 experiment dashboard](docs/assets/s10-dashboard.png)](docs/assets/s10-dashboard.png) | [![Interactive vehicle and person waiting-cost example](docs/assets/v2-about.png)](docs/assets/v2-about.png) |

The independent six-controller V1/V2 dashboard is shown under [Performance results](#performance-results).

## System Architecture

```mermaid
flowchart LR
    UI["React + TypeScript dashboard"] <-->|"REST: catalog, controls, results"| API["FastAPI"]
    API -->|"WebSocket: live frames and events"| UI
    API --> Session["Simulation manager / controlled session"]
    Registry["Controller registry"] --> Session
    Obs["Traffic observations"] --> Session
    Session --> Controls["Fixed-time, density, DQN, approach pressure, Residual RL"]
    Controls --> Fair["Policy fairness / service rules"]
    Session --> Emergency["Ambulance priority"]
    Fair --> Safe["Safe signal layer"]
    Emergency --> Safe
    Safe -->|"phase requests"| TraCI["TraCI adapter"]
    TraCI <--> SUMO["Eclipse SUMO"]
    TraCI --> Obs
    Obs --> Metrics["Metrics collector"]
    Metrics --> API
    Runner["Experiment runner and analysis"] --> Session
    Runner --> Archive["Published CSV / JSON / JSONL"]
    Archive --> API
```

The live service and experiment runner use a shared controlled session. The Gymnasium traffic environment uses the SUMO adapter for agent training. Emergency priority can take precedence over the base controller. The signal layer enforces phase conflicts, minimum green and yellow/all-red clearance. [Architecture notes](docs/architecture.md) · [Backend](docs/backend.md) · [RL integration](docs/rl_integration.md)

## Technology Stack

| Layer | Technology |
| --- | --- |
| Simulation and data | Python, Eclipse SUMO, TraCI, sumolib, NumPy, pandas |
| Learning and inference | Gymnasium, Stable-Baselines3, PyTorch |
| API and streaming | FastAPI, Uvicorn, REST, WebSocket |
| Dashboard | React, TypeScript, Vite, Recharts |
| Tests and source control | pytest, HTTPX, Node.js test runner, Git, GitHub |

[Python dependencies](requirements.txt) · [RL dependencies](requirements-rl.txt) · [Frontend dependencies](frontend/package.json)

## Traffic Control Algorithms

All six use the shared signal-safety layer and can use ambulance priority. The two V2 modes are enabled by the registry setting in [Quick Start](#quick-start).

| Controller | Learning | Objective | Occupancy | Fairness / service protection | Decision |
| --- | --- | --- | --- | --- | --- |
| Fixed-Time | None | Predictable phase service | No | Cyclic service | Alternates greens on a timer |
| Density-Based | None | Serve vehicle queues | No | Max-red rule and green limits | Queue and moving-vehicle score with a switching margin |
| Standard DQN | DQN | Network and entry vehicle delay | No | Shared safety rules | Greedy action from 36 inputs |
| Human-Centric DQN V1 | DQN | Network and entry person delay | Yes | Soft tail cost in training, 90 s phase-service guard in inference | Greedy action from 44 inputs |
| Passenger-Aware Approach Pressure | None | Serve vehicle and passenger queues | Yes | Minimum service and 55 s persistent red-queue rule | Passenger-aware pressure with hysteresis |
| Residual RL V2 | Frozen V1 DQN | Person delay and vehicle-tail trade-off | Yes | Inherited V1 phase guard and pressure service rules | Rule-based override of a V1 proposal when pressure requests a change and the current approach has no ready vehicles or the pressure margin is large |

[Controller code](simulation/controllers/) · [V2 hybrid and pressure design](docs/v2_hybrid_controller.md) · [Residual controller card](models/trafficmind_v2/v2_residual/controller_card.json)

## Reinforcement Learning Architecture

```mermaid
flowchart LR
    SUMO["SUMO via TraCI"] --> Env["Traffic environment / Gymnasium"]
    Env --> Input["36 standard or 44 human-centric features"]
    Input --> Q["DQN Q-network: 64 + 64 hidden units"]
    Q --> Actions["Hold / request north-south / request east-west"]
    Actions --> Policy["Phase-service guard where enabled"]
    Policy --> Safety["Safe phase execution"]
    Safety --> SUMO
    Env --> Reward["Reward and transition"]
    Reward --> Replay["Replay buffer"]
    Replay --> Update["DQN loss with target network"]
    Update --> Q
```

The released DQNs propose an action every five simulated seconds using deterministic CPU inference. V1 adds eight occupancy features across four approaches. Residual V2 reuses this V1 policy and applies a deterministic arbitration rule. The research training candidates are separate configurations. [Environment](docs/rl_environment.md) · [Model cards](docs/final_model_cards.md) · [V2 model selection](docs/v2_model_selection.md)

## Human-Centric Reward Design

Suppose both approaches wait 30 seconds.

| Approach | Vehicle cost | Person cost |
| --- | ---: | ---: |
| Five cars, five people total | 5 × 30 = 150 vehicle·s | 5 × 30 = 150 person·s |
| One bus, 40 people | 1 × 30 = 30 vehicle·s | 40 × 30 = 1,200 person·s |

This simplified reward example illustrates the effect of occupancy. The DQN's actual proposal depends on its observations, and the applied action also depends on service, priority and safety rules. Standard DQN penalizes incremental vehicle delay. Human-Centric V1 penalizes incremental person delay plus a soft excess-wait cost. Both include delays from blocked entry. [Reward equations and worked examples](docs/reward_design.md)

## Fairness Mechanism

V1 combines a soft cost for cumulative vehicle wait above 90 seconds with a deterministic phase-service guard for an eligible unserved approach. Pressure uses its own red-queue service rule. The published Residual candidate retains the V1 policy's phase guard, and its optional vehicle-level guard is disabled. The 90-second threshold is a trigger or reporting threshold, depending on the metric. Longer individual waits are possible. [V1 fairness](docs/fairness.md) · [V2 fairness](docs/v2_fairness.md)

## Emergency Vehicle Priority

When enabled, the priority layer can request the detected ambulance's approach phase before normal policy selection. The same safe phase transitions still apply. In the V2 panel, V1 ambulance wait moved from 18.10 to 0.55 seconds with priority, while overall person wait in that scenario moved from 14.18 to 14.87 seconds per person. [Paired ambulance results](experiments/published/v2-final-v1/ambulance.json)

## TrafficMind V1 and V2

**V1 remains the recommended controller.** Residual V2 improved validation vehicle P95 from 49.43 to 47.13 seconds, while the combined person-delay score rose from 13.96 to 14.58 s/person. It missed the predeclared research validation criterion. That validation outcome determined the recommendation before the independent panel was opened. [Selection results](docs/v2_model_selection.md) · [Pretest lock](experiments/published/v2-final-v1/pretest_lock.json)

## Training and Optimization

V1 completed six CPU training runs across its two DQN families and three agent seeds (7, 21, 42), each reaching 100,000 decisions. Separate development traffic and tail-wait and throughput tolerances guided checkpoint choice. Both released checkpoints are from step 30,000. V2 archived 2,325 research runs across screening, tuning, validation, ablations and resilience studies. Its strongest short-run learning family was trained for 50,400 decisions per seed on three seeds. The deployed research candidate is the Residual hybrid with the V1 checkpoint. [V1 training](docs/final_training.md) · [V2 training](docs/v2_training.md) · [Research inventory](experiments/published/v2-research/groups.json)

## Experimental Methodology

| Panel | Traffic seeds | Controllers | Main panel | Extra ambulance runs | Total successful |
| --- | --- | ---: | ---: | ---: | ---: |
| Historical V1 / S10 | 42–46 | 4 | 100 | 20 | 120/120 |
| Independent V1/V2 | 6000–6019 | 6 | 600 | 120 | 720/720 |

Each main panel uses 300-second runs across balanced, unbalanced, transit-heavy, rush-hour and ambulance traffic. Demands are paired by scenario, seed, duration, priority setting, demand fingerprint and route SHA-256. The added ambulance runs switch priority off while keeping demand paired. Tables below show equally weighted main-panel means. [V1 protocol](docs/final_experiment_protocol.md) · [V2 protocol](docs/v2_final_experiment_protocol.md)

## Performance Results

### Historical V1 / S10

| Controller | Person wait (s/person) | Vehicle wait (s/vehicle) | Entry-inclusive delay (s/person) | Vehicle P95 (s) |
| --- | ---: | ---: | ---: | ---: |
| Fixed-Time | 19.83 | 20.03 | 21.72 | 61.53 |
| Density-Based | 14.88 | 14.45 | 16.31 | 41.06 |
| Standard DQN | 15.49 | 14.44 | 16.71 | 42.32 |
| **Human-Centric V1** | **14.52** | 16.65 | **15.87** | 46.12 |

V1 cut person waiting by **26.76% vs Fixed-Time** and **6.26% vs Standard DQN** overall, and by **36.72% vs Standard DQN** in the transit-heavy scenario. Its overall vehicle P95 was **9.00% higher** than Standard DQN's. Density-Based led on person wait in unbalanced traffic. [Historical results CSV](experiments/published/s10-final-v1/results.csv) · [Analysis report](docs/final_project_report.md)

[![Historical V1 scenario-level person and vehicle waiting times](docs/assets/s10-scenarios.svg)](docs/assets/s10-scenarios.svg)

### Independent V1/V2 panel

| Controller | Person wait (s/person) | Vehicle wait (s/vehicle) | Entry-inclusive (s/person) | Vehicle P95 (s) | Mean run max (s) | Over 90 s (%) | Vehicles / people crossed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed-Time | 19.40 | 20.00 | 20.66 | 60.90 | 103.72 | 1.79 | 143.39 / 602.67 |
| Density-Based | 14.23 | 14.28 | 15.54 | 41.21 | 74.93 | 0.53 | 146.29 / 608.70 |
| Standard DQN | 14.65 | 14.17 | 15.77 | 41.17 | 78.02 | 0.64 | 148.03 / 614.45 |
| **Human-Centric V1 · recommended** | 13.06 | 16.32 | 14.19 | 46.86 | 82.49 | 0.67 | 145.79 / 619.63 |
| Passenger-Aware Approach Pressure | 12.87 | 13.79 | 14.14 | **38.62** | 72.10 | 0.49 | 147.37 / 610.95 |
| **Residual RL V2 · research** | **12.84** | 15.70 | **14.10** | 43.79 | 77.59 | 0.61 | 145.45 / 616.27 |

Relative to V1, Residual reduced mean person waiting by **1.69%** and mean run-level vehicle P95 by **6.55%**. Across all 120 runs per controller, the count of vehicles waiting over 90 seconds fell from **192 to 165**. Residual led in transit-heavy traffic (6.43 vs 6.96 s/person for V1), while V1 led in unbalanced traffic (8.17 vs 8.40) and crossed more people overall. Approach Pressure had lower P95 and higher vehicle throughput than Residual. V2 also missed the study's exploratory person-delay improvement targets against Fixed-Time, Density-Based and Standard DQN. [Full V2 results](docs/v2_final_results.md) · [Independent results CSV](experiments/published/v2-final-v1/results.csv)

[![V1 and V2 results dashboard showing six controllers and 600 main-panel runs](docs/assets/v2-dashboard.png)](docs/assets/v2-dashboard.png)

[![Independent panel person wait, vehicle P95 and paired confidence intervals](docs/assets/v2-genel-ve-guven-araliklari.svg)](docs/assets/v2-genel-ve-guven-araliklari.svg)

<details>
<summary>Independent panel by scenario and seed, including transit and ambulance results</summary>

[![V2 scenario, seed, transit and ambulance metrics](docs/assets/v2-senaryo-seed-ambulans.svg)](docs/assets/v2-senaryo-seed-ambulans.svg)

</details>

<details>
<summary>Long vehicle waits, ablation and resilience measurements</summary>

[![V2 vehicle waiting distribution, ablation and longer-run results](docs/assets/v2-dagilim-ablasyon-dayaniklilik.svg)](docs/assets/v2-dagilim-ablasyon-dayaniklilik.svg)

</details>

## Statistical Evaluation

V1 reports approximate paired 95% Student t intervals over five traffic seeds. The V2 report uses paired 95% bootstrap intervals with 1,000 resamples over 20 traffic seeds. Each overall seed value averages the five scenarios. The V2 dashboard uses 500 resamples for interactive filtering.

For Residual minus V1, the paired person-wait difference was **−0.22 s/person** (95% CI **[−0.65, +0.16]**). The paired vehicle P95 difference was **−3.07 s** (95% CI **[−4.38, −1.81]**). The person-wait interval includes zero. The pressure comparison also includes zero for person wait, and the exploratory comparisons carry no multiple-comparison significance claim. [V1 analysis](experiments/published/s10-final-v1/summary.json) · [V2 analysis](experiments/published/v2-final-v1/summary.json)

## Installation

Use **Python 3.12** and **Node.js 22.18+ within the 22.x series**. The pinned Python dependencies install SUMO 1.29.0, TraCI and the RL packages. Tested on macOS ARM64. Follow the [platform setup guide](docs/installation.md) for Windows and Linux commands, wheel requirements and troubleshooting.

## Quick Start

On macOS or Linux, clone the repository and start the backend.

```bash
git clone --branch feature/rl https://github.com/BURAKakblt/TrafficMind.git
cd TrafficMind
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-rl.txt
TRAFFICMIND_CONTROLLER_MODULES=simulation.controllers.v2_registration \
  python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Start the frontend from the repository root in a second terminal.

```bash
cd frontend
npm ci
npm run dev
```

Open **http://127.0.0.1:5173**. Choose **Canlı Simülasyon** for the live view, **Deney Sonuçları** for the published panels and **Proje Hakkında** for the reward example. FastAPI loads the approved model ZIPs and validates their SHA-256 against the release definitions. Residual reuses the Human-Centric ZIP. The archived panels load without training or rerunning experiments. [Windows and troubleshooting](docs/installation.md) · [Demo guide](docs/demo_guide.md)

## Project Structure

```text
TrafficMind/
├── backend/                  FastAPI service and WebSocket streaming
├── frontend/                 React dashboard and frontend tests
├── simulation/               SUMO network, scenarios, controllers and metrics
├── reinforcement_learning/   Gymnasium adapter, rewards, training and inference
├── experiments/
│   └── published/            Versioned runs, analysis and research inventory
├── models/                   Released CPU policies and controller cards
├── tests/                    Python regression and SUMO integration tests
└── docs/                     Reports, protocols, guides and screenshots
```

## Testing

Use the Python environment from installation and run the backend checks from the project root. The headless SUMO integration tests open local sockets.

```bash
python -m pip check
python -m pytest -q
python -c "from experiments.final_evaluation import verify_models; print(verify_models())"
npm --prefix frontend test
npm --prefix frontend run typecheck
npm --prefix frontend run build
git diff --check
```

[Testing guide](docs/testing.md) · [Model compatibility and checksums](docs/rl_integration.md)

## Reproducibility

The published archives carry the raw runs, run IDs, seed ranges, route hashes and model hashes. Use the raw data to verify reported effects without retraining. The experiment protocols describe the frozen comparison matrices. Keep generated simulation output in the ignored local output directories.

| Archive | Raw runs | Summary and lock |
| --- | --- | --- |
| Historical V1 | [CSV](experiments/published/s10-final-v1/results.csv) · [JSON](experiments/published/s10-final-v1/results.json) | [Statistics](experiments/published/s10-final-v1/summary.json) · [Model hashes](experiments/published/s10-final-v1/model_hashes.json) |
| Independent V1/V2 | [CSV](experiments/published/v2-final-v1/results.csv) · [JSONL](experiments/published/v2-final-v1/runs.jsonl) | [Statistics](experiments/published/v2-final-v1/summary.json) · [Lock](experiments/published/v2-final-v1/pretest_lock.json) |
| V2 research | [Experiment inventory](experiments/published/v2-research/experiments.csv) | [Training records](experiments/published/v2-research/training.json) · [Environment](experiments/published/v2-research/environment.json) |

## Limitations

The experiments use one synthetic intersection with assumed passenger occupancies. Waits are right-censored at the episode horizon. Selection uses a limited set of training seeds. Signal-safety counters describe the simulated runs. In the V2 independent panel, zero signal violations and one SUMO emergency-braking warning were recorded.

## Future Work

Calibrate traffic flows and occupancies from field measurements, extend evaluation to coordinated intersections, and test robustness on more independent traffic and longer episodes. A field deployment would require separate safety and operational validation.

## Contributors

- **Selver Sude Özdemir** contributed the RL environment, reward and fairness design, DQN training and integration, and dashboard updates. [GitHub profile](https://github.com/SelverSudeOzdemir)
- **Burak Akbulut** contributed the SUMO simulation, classical controllers, emergency priority, metrics and experiments infrastructure, FastAPI/WebSocket service and React dashboard. [GitHub profile](https://github.com/BURAKakblt)

## Documentation

- [Final academic report](docs/final_project_report.md) · [V2 research report](docs/v2_final_results.md)
- [Architecture](docs/architecture.md) · [Model cards](docs/final_model_cards.md) · [Reward design](docs/reward_design.md)
- [Installation](docs/installation.md) · [Demo guide](docs/demo_guide.md) · [Presentation guide](docs/presentation_guide.md)
