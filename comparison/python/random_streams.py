"""Reproduce the keyed draws used by abmseed."""
import numpy as np

GAMMA = np.uint64(0x9E3779B97F4A7C15)
LOW32 = np.uint64(0xFFFFFFFF)


def mix(value):
    value = (value ^ (value >> 30)) * np.uint64(0xBF58476D1CE4E5B9)
    value = (value ^ (value >> 27)) * np.uint64(0x94D049BB133111EB)
    return value ^ (value >> 31)


def draw(seed, tick, agent_ids, stream):
    with np.errstate(over="ignore"):
        key = mix(np.uint64(seed) ^ GAMMA)
        return mix(mix(key ^ np.uint64(tick)) ^ (np.uint64(stream << 32) | agent_ids))


def sample(seed, tick, agent_ids, limit, stream=2):
    draws = draw(seed, tick, agent_ids, stream)
    threshold = (1 << 32) % limit
    with np.errstate(over="ignore"):
        products = (draws & LOW32) * np.uint64(limit)
        retry = (products & LOW32) < threshold
        while np.any(retry):
            draws[retry] = mix(draws[retry] + GAMMA)
            products[retry] = (draws[retry] & LOW32) * np.uint64(limit)
            retry = (products & LOW32) < threshold
    return (products >> 32).astype(np.intp)
