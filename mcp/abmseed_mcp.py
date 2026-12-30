"""MCP server that runs abmseed's built-in agent-based models over stdio."""
import abmseed as ab
from mcp.server import MCPServer

# Limits keep one tool call short enough for an assistant to wait for.
MAX_CELLS = 250_000
MAX_AGENTS = 100_000
MAX_STEPS = 10_000
MAX_WORK = 200_000_000  # (cells or agents) x steps
MAX_SEEDS = 100

GRID = {"width": 64, "height": 64}
# Model name -> (what it shows, default parameters). "seed" is added to every model.
MODELS = {
    "Schelling": ("Residential segregation", {**GRID, "density": 80, "threshold": 40}),
    "Voter": ("Opinion copying between neighbors", {**GRID, "density": 50}),
    "Ising": ("Spins at a temperature and external field", {**GRID, "temperature": 2.27, "field": 0.0}),
    "RandomWalk": ("Independent random walkers", {"walkers": 1000, "dimensions": 2}),
    "Percolation": ("Sites open until a cluster spans the grid", dict(GRID)),
    "Sandpile": ("Abelian sandpile avalanches", {"width": 40, "height": 40}),
    "Epidemic": ("SIR/SIRS epidemic on a grid",
                 {**GRID, "initial": 5, "infection": 0.3, "recovery": 0.1, "waning": 0.0}),
    "CulturalDissemination": ("Axelrod culture model", {"width": 30, "height": 30, "features": 3, "traits": 10}),
    "BoundedConfidence": ("Deffuant opinion dynamics", {"agents": 500, "threshold": 20, "rate": 30}),
    "ThresholdCascade": ("Granovetter threshold model", {"agents": 100, "low": 0, "high": 50}),
    "Herding": ("Kirman herding between two options",
                {"agents": 100, "initial": 50, "spontaneous": 0.002, "imitation": 0.01}),
    "SpatialDilemma": ("Nowak-May spatial prisoner's dilemma", {**GRID, "cooperators": 90, "temptation": 185}),
    "Sugarscape": ("Wealth from foraging, with tax and redistribution",
                   {"width": 50, "height": 50, "agents": 400, "tax": 0, "redistribution": 0}),
    "MinorityGame": ("Agents try to be on the smaller side", {"agents": 101, "memory": 3, "strategies": 2}),
    "Traffic": ("Nagel-Schreckenberg traffic", {"length": 1000, "cars": 200, "max_speed": 5, "slowdown": 20}),
    "AntForaging": ("Ants foraging with pheromone",
                    {**GRID, "ants": 100, "evaporation": 0.05, "diffusion": 0.1}),
    "PreferentialAttachment": ("Network growth by preferential attachment", {"nodes": 1000, "edges_per_node": 2}),
    "DoubleAuction": ("Zero-intelligence double auction",
                      {"buyers": 50, "sellers": 50, "max_price": 200, "budget": True}),
    "Exchange": ("Random wealth exchange", {"population": 1000, "minimum": 1}),
}

server = MCPServer(
    "abmseed",
    instructions="Run reproducible agent-based simulations. The same parameters and seed give the same result.",
)


def _check(params: dict, steps: int, runs: int = 1) -> None:
    if not 0 <= steps <= MAX_STEPS:
        raise ValueError(f"steps must be between 0 and {MAX_STEPS}")
    cells = params.get("width", 1) * params.get("height", 1)
    if cells > MAX_CELLS:
        raise ValueError(f"width x height must be at most {MAX_CELLS}")
    for key in ("agents", "walkers", "cars", "ants", "nodes", "population", "buyers", "sellers", "length"):
        if params.get(key, 0) > MAX_AGENTS:
            raise ValueError(f"{key} must be at most {MAX_AGENTS}")
    size = max(cells, *(params.get(k, 0) for k in ("agents", "walkers", "ants", "nodes", "population", "length")))
    if size * max(steps, 1) * runs > MAX_WORK:
        raise ValueError("this run is too large; use a smaller size, fewer steps or fewer seeds")


@server.tool()
def list_models() -> list[dict]:
    """List the available models with what each shows and its default parameters."""
    return [{"model": name, "shows": shows, "parameters": {**defaults, "seed": 1}}
            for name, (shows, defaults) in MODELS.items()]


@server.tool()
def run_model(model: str, steps: int = 100, seed: int = 1,
              parameters: dict[str, float | bool] | None = None, samples: int = 1) -> dict:
    """Run one model and return its statistics.

    `parameters` overrides the defaults shown by list_models. `samples` returns
    that many evenly spaced observations (1 to 100); 1 returns only the final state.
    """
    if model not in MODELS:
        raise ValueError(f"unknown model {model!r}; call list_models")
    if not 1 <= samples <= 100:
        raise ValueError("samples must be between 1 and 100")
    defaults = MODELS[model][1]
    unknown = set(parameters or {}) - set(defaults)
    if unknown:
        raise ValueError(f"unknown parameters for {model}: {sorted(unknown)}")
    params = dict(defaults)
    for key, value in (parameters or {}).items():
        # JSON numbers may arrive as floats; integer parameters must be whole.
        if type(defaults[key]) is int:
            if value != int(value):
                raise ValueError(f"{key} must be an integer")
            value = int(value)
        params[key] = value
    _check(params, steps)
    instance = getattr(ab, model)(**params, seed=seed)
    series, done = [], 0
    for index in range(1, samples + 1):
        target = steps * index // samples
        series.append(instance.step(target - done))
        done = target
    return {"model": model, "parameters": {**params, "seed": seed}, "steps": steps, "observations": series}


@server.tool()
def compare_schelling(thresholds: list[int], seeds: int = 20, steps: int = 50,
                      width: int = 64, height: int = 64, density: int = 80) -> dict:
    """Paired comparison of Schelling satisfaction thresholds on the same initial grids.

    Give exactly two thresholds (percent). Returns ab.compare's per-seed results
    and the mean difference with a 95% bootstrap interval.
    """
    if len(thresholds) != 2:
        raise ValueError("give exactly two thresholds")
    if not 2 <= seeds <= MAX_SEEDS:
        raise ValueError(f"seeds must be between 2 and {MAX_SEEDS}")
    _check({"width": width, "height": height}, steps, runs=2 * seeds)
    return ab.compare(width, height, density, thresholds, list(range(seeds)), steps)


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
