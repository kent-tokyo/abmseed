from typing import Any, Sequence, TypedDict, final

class _SchellingStats(TypedDict):
    tick: int
    moves: int
    unhappy_count: int
    population: int
    same_neighbor_share: float | None

class _FlockStats(TypedDict):
    tick: int
    population: int
    polarization: float

class _Boid(TypedDict):
    x: float
    y: float
    vx: float
    vy: float

class _CrowdStats(TypedDict):
    tick: int
    active: int
    exited: int
    blocked_last_step: int

class _PedestrianState(TypedDict):
    position: list[float]
    next_waypoint: int
    exit_tick: int | None

class _Wealth(TypedDict):
    tick: int
    total: int
    empty: int
    gini: float

class _MarketStats(TypedDict):
    time: int
    stock: int
    supplied: int
    sold: int
    missed: int
    processed: int

@final
class Graph:
    def __init__(self) -> None: ...
    def add_node(self) -> int: ...
    def add_edge(self, a: int, b: int) -> bool: ...
    def remove_edge(self, a: int, b: int) -> bool: ...
    def neighbors(self, node: int) -> list[int]: ...
    @property
    def node_count(self) -> int: ...
    @property
    def edge_count(self) -> int: ...

@final
class Schelling:
    def __init__(self, width: int, height: int, density: int, threshold: int, seed: int) -> None: ...
    @staticmethod
    def from_cells(width: int, height: int, cells: Sequence[int], threshold: int, seed: int) -> Schelling: ...
    def snapshot(self) -> bytes: ...
    def step(self, steps: int) -> _SchellingStats: ...
    def step_traced(self) -> list[dict[str, Any]]: ...
    def first_divergence(self, other_threshold: int, steps: int) -> list[Any] | None: ...

@final
class Flock:
    def __init__(self, width: float, height: float, radius: float, separation: float, speed: float, dt: float, boids: Sequence[tuple[float, float, float, float]]) -> None: ...
    def step(self, steps: int) -> _FlockStats: ...
    def snapshot(self) -> list[_Boid]: ...
    def neighbors(self, id: int) -> list[int]: ...

@final
class Crowd:
    def __init__(self, config_json: str, people_json: str) -> None: ...
    def step(self, steps: int) -> _CrowdStats: ...
    def snapshot(self) -> list[_PedestrianState]: ...

def compare(width: int, height: int, density: int, thresholds: tuple[int, int] | list[int], seeds: Sequence[int], steps: int) -> dict[str, Any]: ...
def exchange(population: int, minimum: int, seed: int, steps: int) -> _Wealth: ...
def market(buyers: int, stock: int, seed: int, events: int) -> _MarketStats: ...
def create_record(width: int, height: int, density: int, thresholds: tuple[int, int] | list[int], seed: int, steps: int) -> dict[str, Any]: ...
def replay_record(record: dict[str, Any]) -> dict[str, Any]: ...
