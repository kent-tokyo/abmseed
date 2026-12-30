# Jupyter tutorials

| Notebook | What you learn |
| --- | --- |
| [01_first_experiment.ipynb](01_first_experiment.ipynb) | Run the built-in Schelling model, load results into pandas, sweep a parameter, compare two conditions on the same seeds, save and resume a run |
| [02_custom_agents.ipynb](02_custom_agents.ipynb) | Write your own agent class, use keyed random draws, run an experiment, analyze it with pandas and Polars, compare candidates pair by pair |
| [03_from_mesa.ipynb](03_from_mesa.ipynb) | Port the Mesa Boltzmann wealth model and check that every value matches, then replace `batch_run` |
| [04_mesa_bulk.ipynb](04_mesa_bulk.ipynb) | Keep a Mesa model and replace its agent loops with `abmseed.bulk` ([Colab](https://colab.research.google.com/github/kent-tokyo/abmseed/blob/main/examples/tutorials/04_mesa_bulk.ipynb)) |
| [05_modelly_bulk.ipynb](05_modelly_bulk.ipynb) | The same with a Modelly model ([Colab](https://colab.research.google.com/github/kent-tokyo/abmseed/blob/main/examples/tutorials/05_modelly_bulk.ipynb)) |

The [Mesa migration guide](../../docs/mesa-migration.md) covers the same ground as a reference.

## Run the notebooks

Use Python 3.10 or later in a virtual environment.

```sh
python -m pip install -r examples/tutorials/requirements.txt
jupyter lab examples/tutorials
```

To try changes to abmseed itself, build and install the wheel from this checkout first:

```sh
python -m pip install 'maturin>=1.9,<2'
maturin build --release --locked --manifest-path crates/abmseed-py/Cargo.toml
python -m pip install target/wheels/*.whl
```

## How the notebooks are tested

The `Notebooks` workflow builds the wheel, installs [ci-requirements.txt](ci-requirements.txt), and runs every notebook top to bottom with a fresh kernel. A failing assertion or exception fails the check. The workflow also runs every Python block in the migration guide.

```sh
python scripts/run-notebooks.py examples/tutorials/*.ipynb examples/research/*.ipynb
python scripts/check-doc-snippets.py docs/mesa-migration.md
```

Commit notebooks without outputs. The runner rejects notebooks that contain stored outputs. In JupyterLab, use Edit > Clear Outputs of All Cells before saving.
