# explainLLM — User Manual

## Overview

explainLLM is a research/demo toolkit for generating, validating, and rendering explanations for language-model outputs and for evaluating model behavior on software-engineering datasets. The repository contains code for data preparation, model inference routing, validation pipelines, a small GUI, evaluation harnesses, and reporting templates.

## Features

- Local CLI and GUI for running inference and explanation flows
- Data loaders for datasets under `data/` (e.g., `bugsinpy`, `reqbench`)
- Modular model inference under `modules/`
- Validation and evaluation pipelines in `modules/validation/` and `evaluation/`
- HTML report templates in `app/`

## Requirements

- Python 3.8+ (recommended 3.10+)
- Virtual environment (venv/conda)
- System packages as needed for models (GPU drivers if using GPU)
- Python dependencies listed in `Requirements.txt` (or `pyproject.toml`)

## Installation

1. Clone the repo and open the workspace.

2. Create and activate a virtual environment:

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
```

3. Install Python dependencies:

```powershell
pip install -r Requirements.txt
```

4. (Optional) If you prefer `pip` from `pyproject.toml` / `poetry`, follow your toolchain.

## Configuration

- Primary configuration is in `config.yaml` at the repo root. Edit to set paths, model choices, and runtime options.
- Database or persistence options live in `db.py` (inspect the file to understand connection behavior).

Files referenced in the codebase:

- [config.yaml](config.yaml)
- [Requirements.txt](Requirements.txt)
- [main.py](main.py) — primary CLI entrypoint
- [gui.py](gui.py) — launches the GUI

## Running the system

CLI (headless):

```powershell
python main.py [subcommand] [options]
```

Common subcommands and patterns:

- Data preprocessing: `modules/validation/preprocess_*.py` scripts and dataset-specific preprocessors under `modules/validation/`.
- Run an evaluation: `python evaluation/run_evaluation.py` (see that file for available flags).

GUI (web dashboard):

```powershell
python gui.py
```

The GUI serves static HTML in `app/` and renders generated reports. Key UI files:

- [app/explainllm_dashboard.html](app/explainllm_dashboard.html)
- [app/debug.html](app/debug.html)
- [app/report.html](app/report.html)
- [app/validation.html](app/validation.html)

Open the dashboard in your browser at the address printed by `gui.py` (usually `http://localhost:####`).

## Modules and Code Layout

- `modules/` — core modular code for inference, routing, loading and evaluation.
  - `modules/inference_router.py` — routes requests to model backends.
  - `modules/project_loader.py` — loads project artifacts for dataset evaluation.
  - `modules/debugging/` — debugging helpers and local model wrappers.
  - `modules/explainability/` — rendering helpers and HTML report templates.
  - `modules/validation/` — preprocessing, embedding, validators (see `gpt5_validator.py`, `pipeline.py`).

- `data/` — dataset checkouts and dataset-specific helper scripts.

- `evaluation/` — evaluation harnesses and scripts (use `run_evaluation.py`).

- `notebooks/` — exploratory notebooks used during development.

## Typical Workflows

1. Preprocess dataset
   - Run dataset-specific preprocessing in `modules/validation/` (e.g., `preprocess_bugsinpy.py`).

2. Configure `config.yaml` to point at data, model choices, and output paths.

3. Run inference via `main.py` or the GUI. For headless batched runs, prefer `main.py` commands or the evaluation harness.

4. Generate reports — HTML output appears under `output/` (e.g., `explanation_report.html`, `conformance_report.json`).

## Evaluation & Reports

- Output artifacts are written to `output/` by evaluation scripts. Example files included:
  - `output/explanation_report.html`
  - `output/conformance_report.json`

- The report templates used to render HTML are in `modules/explainability/templates/`.

## Tests

- Project tests (if any) live in `tests/`. Run them with your test runner (e.g., `pytest`).

## Troubleshooting

- Missing dependencies: ensure `Requirements.txt` is installed and your virtualenv is active.
- Import errors: check Python path and that you run commands from the repo root.
- Model errors: ensure model files/credentials are available and GPU drivers installed if required.
- Port conflicts for GUI: change the port in `gui.py` or stop the process using that port.

If you see persistent errors, run the failing script directly (e.g., `python main.py ...`) and inspect the stack trace.

## FAQ

- Q: How do I add a new dataset?
  - A: Add the dataset under `data/` and write a preprocessing script in `modules/validation/`. Update `config.yaml` and any loader code in `modules/project_loader.py`.

- Q: Where do model backends live?
  - A: Model wrappers live in `modules/debugging/` and the router is `modules/inference_router.py`. Add new backends by following the router's adapter interface.

## Contributing

- Fork, create a branch, and open a PR. Run tests and ensure code follows the existing style.

## Contact

For further help, open an issue in the repository or contact the project maintainer listed in the README.

---

File created: [USER_MANUAL.md](USER_MANUAL.md)
