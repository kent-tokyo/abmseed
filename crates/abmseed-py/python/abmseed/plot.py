"""Matplotlib helpers for abmseed models.

Install with ``pip install "abmseed[plot]"`` (or install matplotlib yourself).
The engine does not import this module, so matplotlib stays optional.

* :func:`lattice` draws a grid model (Schelling, Voter, Ising, Percolation).
* :func:`lattice_rgb` returns the same picture as an ``(height, width, 3)``
  ``uint8`` array, for saving or for tests.
* :func:`agents` draws Flock boids as arrows or Crowd pedestrians as discs.
* :func:`series` plots observations from ``step_series`` or a DataCollector.
* :func:`animate` steps a model and returns a ``FuncAnimation``; :func:`save`
  writes it as GIF (Pillow) or MP4 (ffmpeg).

Colours are fixed per model so that frames and figures compare across runs.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable, Mapping, Sequence

__all__ = [
    "PALETTES",
    "lattice",
    "lattice_rgb",
    "agents",
    "series",
    "animate",
    "save",
]

# Okabe-Ito colours for categories (readable with colour-vision deficiencies).
PALETTES: dict[str, dict[int, str]] = {
    "schelling": {0: "#f2f2f2", 1: "#0072b2", 2: "#e69f00"},
    "voter": {0: "#56b4e9", 1: "#d55e00"},
    "ising": {-1: "#262626", 1: "#f2f2f2"},
    "percolation": {0: "#262626", 1: "#f2f2f2"},
}
_CLUSTER_COLOURS = (
    "#0072b2", "#e69f00", "#009e73", "#cc79a7", "#56b4e9", "#d55e00", "#f0e442",
    "#6a3d9a", "#b15928", "#1f78b4", "#33a02c", "#fb9a99",
)
_KINDS = {"Schelling": "schelling", "Voter": "voter", "Ising": "ising", "Percolation": "percolation"}


def _pyplot():
    try:
        import matplotlib.pyplot as plt
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise ImportError(
            'abmseed.plot needs matplotlib: pip install "abmseed[plot]"'
        ) from error
    return plt


def _rgb(colour: str) -> tuple[int, int, int]:
    colour = colour.lstrip("#")
    return tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _kind(model: Any, kind: str | None) -> str:
    if kind is not None:
        if kind not in PALETTES:
            raise ValueError(f"unknown kind {kind!r}; expected one of {sorted(PALETTES)}")
        return kind
    name = type(model).__name__
    if name not in _KINDS:
        raise ValueError("pass kind= when drawing raw cells")
    return _KINDS[name]


def lattice_rgb(
    model: Any,
    width: int,
    *,
    kind: str | None = None,
    clusters: bool = False,
    palette: Mapping[int, str] | None = None,
) -> Any:
    """Colour each cell of a grid model; returns a ``(height, width, 3)`` uint8 array.

    ``model`` is a Schelling, Voter, Ising or Percolation instance, or a
    sequence of cell values with ``kind`` given. Cells are row-major
    (index ``y * width + x``). With ``clusters=True`` a Percolation model
    colours each open cluster by its label instead of open/closed.
    """
    import numpy as np

    kind = _kind(model, kind)
    cells = list(model.snapshot()) if hasattr(model, "snapshot") else list(model)
    if width <= 0 or len(cells) % width:
        raise ValueError(f"{len(cells)} cells do not fill rows of width {width}")
    colours = dict(PALETTES[kind])
    if palette is not None:
        colours.update(palette)
    table = {value: _rgb(c) for value, c in colours.items()}
    if clusters:
        if kind != "percolation" or not hasattr(model, "labels"):
            raise ValueError("clusters=True needs a Percolation model")
        labels = model.labels()
        closed = table[0]
        pixels = [
            closed if label is None else _rgb(_CLUSTER_COLOURS[label % len(_CLUSTER_COLOURS)])
            for label in labels
        ]
    else:
        try:
            pixels = [table[value] for value in cells]
        except KeyError as error:
            raise ValueError(f"no colour for cell value {error.args[0]!r} in {kind}") from None
    return np.array(pixels, dtype=np.uint8).reshape(len(cells) // width, width, 3)


def lattice(
    model: Any,
    width: int,
    *,
    ax: Any = None,
    kind: str | None = None,
    clusters: bool = False,
    palette: Mapping[int, str] | None = None,
    title: str | None = None,
) -> Any:
    """Draw a grid model on ``ax`` (a new figure if omitted); returns the ``AxesImage``."""
    plt = _pyplot()
    if ax is None:
        _, ax = plt.subplots()
    image = ax.imshow(
        lattice_rgb(model, width, kind=kind, clusters=clusters, palette=palette),
        interpolation="nearest",
    )
    ax.set_xticks([])
    ax.set_yticks([])
    if title is not None:
        ax.set_title(title)
    return image


def agents(
    model: Any,
    width: float,
    height: float,
    *,
    ax: Any = None,
    config: Mapping[str, Any] | None = None,
    colour: str = "#0072b2",
) -> Any:
    """Draw a Flock (arrows along velocity) or Crowd (discs) on a ``width`` x ``height`` area.

    For a Crowd, pass the ``config`` used to build it to draw obstacles and
    the true pedestrian radius; pedestrians who have left are not drawn.
    Returns the artist that holds the agents.
    """
    plt = _pyplot()
    if ax is None:
        _, ax = plt.subplots()
    state = model.snapshot()
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.set_aspect("equal")
    if type(model).__name__ == "Flock":
        artist = ax.quiver(
            [b["x"] for b in state], [b["y"] for b in state],
            [b["vx"] for b in state], [b["vy"] for b in state],
            color=colour, angles="xy", pivot="middle",
        )
    elif type(model).__name__ == "Crowd":
        from matplotlib.collections import PatchCollection
        from matplotlib.patches import Circle, Rectangle

        if config is not None:
            for lower, upper in config.get("obstacles", []):
                ax.add_patch(Rectangle(
                    lower, upper[0] - lower[0], upper[1] - lower[1],
                    facecolor="#bdbdbd", edgecolor="#7f7f7f",
                ))
        radius = float(config["radius"]) if config is not None else 0.25
        discs = [Circle(p["position"], radius) for p in state if p["exit_tick"] is None]
        artist = ax.add_collection(PatchCollection(discs, facecolor=colour, edgecolor="none"))
    else:
        raise ValueError("agents() draws Flock or Crowd models")
    return artist


def series(
    observations: Any,
    keys: Sequence[str] | str,
    *,
    x: str = "tick",
    ax: Any = None,
    by: str | None = None,
    labels: Mapping[str, str] | None = None,
) -> list[Any]:
    """Plot one line per key against ``x``.

    ``observations`` is a list of dicts (``step_series``), a DataCollector
    (its model rows), or a pandas or Polars DataFrame. ``by`` splits the rows
    into one line per value of that column, for example ``by="seed"`` or
    ``by="candidate"``. Missing or None values leave gaps. Returns the lines.
    """
    plt = _pyplot()
    if isinstance(keys, str):
        keys = [keys]
    rows = _rows(observations)
    if ax is None:
        _, ax = plt.subplots()
    groups: dict[Any, list[Mapping[str, Any]]] = {}
    for row in rows:
        groups.setdefault(row.get(by) if by is not None else None, []).append(row)
    lines = []
    for key in keys:
        name = (labels or {}).get(key, key)
        for group, members in groups.items():
            xs = [row.get(x, i) for i, row in enumerate(members)]
            ys = [float("nan") if row.get(key) is None else row[key] for row in members]
            label = name if by is None else f"{name} ({by}={group})"
            (line,) = ax.plot(xs, ys, label=label)
            lines.append(line)
    ax.set_xlabel(x)
    if len(lines) > 1:
        ax.legend()
    else:
        ax.set_ylabel((labels or {}).get(keys[0], keys[0]))
    return lines


def _rows(observations: Any) -> list[Mapping[str, Any]]:
    if hasattr(observations, "to_dicts"):  # Polars
        return observations.to_dicts()
    if hasattr(observations, "to_dict") and hasattr(observations, "columns"):  # pandas
        return observations.to_dict("records")
    if hasattr(observations, "model_rows"):  # DataCollector
        return observations.model_rows()
    rows = list(observations)
    if rows and not isinstance(rows[0], Mapping):
        raise TypeError("observations must be dicts, a DataCollector or a DataFrame")
    return rows


def animate(
    model: Any,
    frames: int,
    draw: Callable[[Any, Any], Any],
    *,
    steps_per_frame: int = 1,
    interval: int = 100,
    figsize: tuple[float, float] | None = None,
    title: Callable[[Any], str] | None = None,
) -> Any:
    """Animate ``frames`` frames: the first shows the current state, each
    later frame advances the model by ``steps_per_frame`` steps.

    ``draw(model, ax)`` draws one frame, for example
    ``lambda m, ax: lattice(m, 64, ax=ax)``. ``title(observation)`` sets a
    per-frame title from ``model.observe()`` or the last ``step`` result.
    The model is advanced while the animation is rendered or saved, once.
    """
    plt = _pyplot()
    from matplotlib.animation import FuncAnimation

    if frames < 1 or steps_per_frame < 1:
        raise ValueError("frames and steps_per_frame must be positive")
    fig, ax = plt.subplots(figsize=figsize)
    last: dict[str, Any] = {"frame": -1, "stats": None}

    def update(frame: int) -> Iterable[Any]:
        if frame <= last["frame"]:
            return []
        if frame > 0:
            last["stats"] = model.step(steps_per_frame)
        elif hasattr(model, "observe"):
            last["stats"] = model.observe()
        last["frame"] = frame
        ax.clear()
        draw(model, ax)
        if title is not None:
            ax.set_title(title(last["stats"]))
        return ax.get_children()

    animation = FuncAnimation(
        fig, update, frames=frames, interval=interval, repeat=False, cache_frame_data=False,
    )
    plt.close(fig)
    return animation


def save(animation: Any, path: str, *, fps: int = 10) -> None:
    """Save an animation: ``.gif`` with Pillow, anything else with ffmpeg."""
    writer = "pillow" if str(path).lower().endswith(".gif") else "ffmpeg"
    animation.save(path, writer=writer, fps=fps)
