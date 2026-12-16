"""Collect model and agent observations from custom Python simulations."""
from collections.abc import Callable, Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Protocol


class Model(Protocol):
    def step(self) -> None: ...
    def metrics(self) -> Mapping[str, Any]: ...


@dataclass
class DataCollector:
    """Long-form snapshots. Reporters must not modify the simulation."""
    models: list[dict] = field(default_factory=list)
    agents: list[dict] = field(default_factory=list)

    def collect(self, model: Model, candidate: str, seed: int, tick: int,
                agent_metrics: Callable[[Any], Mapping[Any, Mapping]] | None = None) -> None:
        key = dict(candidate=candidate, seed=seed, tick=tick)
        metrics = deepcopy(dict(model.metrics()))
        records = [] if agent_metrics is None else [
            dict(**key, agent_id=agent, metrics=deepcopy(dict(values)))
            for agent, values in agent_metrics(model).items()
        ]
        self.models.append(dict(**key, metrics=metrics))
        self.agents.extend(records)


def run(factory: Callable[[dict, int], Model], candidates: Mapping[str, dict],
        seeds: Iterable[int], ticks: Iterable[int], *,
        agent_metrics: Callable[[Any], Mapping[Any, Mapping]] | None = None) -> DataCollector:
    """Run factory(parameters, seed) independently for each candidate and seed."""
    seeds, ticks = tuple(seeds), tuple(ticks)
    if not candidates or any(not isinstance(k, str) or not k for k in candidates):
        raise ValueError("provide named candidates")
    if not seeds or any(type(s) is not int or not 0 <= s < 2**64 for s in seeds) or len(set(seeds)) != len(seeds):
        raise ValueError("provide distinct unsigned 64-bit seeds")
    if not ticks or any(type(t) is not int or t < 0 for t in ticks) or any(
            a >= b for a, b in zip(ticks, ticks[1:])):
        raise ValueError("ticks must be increasing nonnegative integers")
    result = DataCollector()
    for name, parameters in candidates.items():
        for seed in seeds:
            model = factory(deepcopy(parameters), seed)
            current = 0
            for tick in ticks:
                while current < tick:
                    model.step()
                    current += 1
                result.collect(model, name, seed, tick, agent_metrics)
    return result
