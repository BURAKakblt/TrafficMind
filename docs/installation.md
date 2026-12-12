# Local installation

TrafficMind runs locally with Python 3.12, Node.js 22.18+ within the 22.x line, Git and a browser. The dashboard uses a headless SUMO process. The application loads the two released CPU models from the repository. The V2 live controls are enabled with the registry setting below.

The full setup and live simulation were exercised on **macOS ARM64**, with Python 3.12.1, SUMO/TraCI 1.29.0 and Node.js 22.22.0. Windows and Linux instructions follow the same project entry points. Runtime on those platforms remains unverified.

## Clone

```bash
git clone --branch feature/rl https://github.com/BURAKakblt/TrafficMind.git
cd TrafficMind
```

## macOS and Linux

Run these commands from the repository root.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-rl.txt
python -m pip check
sumo --version
TRAFFICMIND_CONTROLLER_MODULES=simulation.controllers.v2_registration \
  python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The pinned SUMO wheel supports macOS 15+ ARM64 and Linux x86-64/ARM64 with glibc 2.28+. Check the wheel listings for your architecture and operating system. [SUMO wheel files](https://pypi.org/project/eclipse-sumo/1.29.0/#files) · [Node.js builds](https://nodejs.org/en/download/archive/v22.22.0)

## Windows PowerShell

Use x64 Python 3.12 on Windows for the pinned SUMO wheel. Run these commands from the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-rl.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\sumo.exe --version
$env:TRAFFICMIND_CONTROLLER_MODULES = "simulation.controllers.v2_registration"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The commands use the virtual environment by explicit path, so PowerShell activation is optional. The published V2 research runners use POSIX process controls. These Windows steps cover the application and inference. [V2 training environment](v2_training.md)

## Start React

Start the frontend from the repository root in a second terminal.

```bash
cd frontend
node --version
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. API health is available at `http://127.0.0.1:8000/api/health`, API documentation at `http://127.0.0.1:8000/docs`, and live streaming at `ws://127.0.0.1:8000/ws/simulation`. The experiments page reads `experiments/published/` when using the default results root.

Browser simulation commands and the WebSocket use the configured origin allowlist. Include the frontend's full origin in `TRAFFICMIND_CORS_ORIGINS` when using a custom host or port. The app is designed to be served on loopback for local use.

## Dependencies and model files

[`requirements-rl.txt`](../requirements-rl.txt) includes [`requirements.txt`](../requirements.txt) and adds Gymnasium, PyTorch and Stable-Baselines3. The base requirements include the `eclipse-sumo` binary and data package, TraCI, sumolib, the web stack and Python tests.

The project loads the approved CPU releases from these directories.

- [Standard DQN model package](../models/standard_dqn/final/final-20261210-v1/) with `model.zip` and `model_card.json`.
- [Human-Centric DQN V1 model package](../models/human_centric_dqn/final/final-20261210-v1/) with `model.zip` and `model_card.json`.
- [Residual RL V2 controller card](../models/trafficmind_v2/v2_residual/controller_card.json), which references the Human-Centric V1 ZIP.

Verify both releases from the root with `python -c "from experiments.final_evaluation import verify_models; print(verify_models())"` or use the explicit Windows virtual-environment interpreter. The loader validates approved paths, observation/action contracts and ZIP digests before CPU policy loading. [Model integration](rl_integration.md)

## Troubleshooting

| Symptom | Check |
| --- | --- |
| pip reports no compatible SUMO distribution | Use Python 3.12 on a platform in the wheel list. The resolver accepts an external SUMO binary under `SUMO_HOME/bin/`, but the pinned requirements still include the PyPI SUMO package. See the official installation options if a native build is needed. [SUMO installation](https://sumo.dlr.de/docs/Installing/index.html) |
| DQN controller unavailable | Install `requirements-rl.txt` in the same environment that starts Uvicorn. Verify both model files and their hashes. |
| Four live modes appear | Set `TRAFFICMIND_CONTROLLER_MODULES=simulation.controllers.v2_registration` in the backend terminal and restart it. Keep the published V2 verification file in the clone. |
| UI shows a disconnected API or stream | Start both processes, check `/api/health`, verify the frontend origin and ensure Uvicorn has the `websockets` dependency. If ports change, set `VITE_API_BASE_URL` and `TRAFFICMIND_CORS_ORIGINS` to match before restarting the processes. [Frontend environment example](../frontend/.env.example) |
| Vite rejects Node or the UI port is occupied | Check `node --version` in the same terminal and release port 5173 or configure a matching frontend origin. |
| Optional macOS GUI test skips | The GUI check requires XQuartz. The web dashboard and headless SUMO run without it. |
