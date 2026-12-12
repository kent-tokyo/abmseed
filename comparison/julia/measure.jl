# Measure the upstream comparison models and preserve all timing samples.
using BenchmarkTools
using Random

engine, repo = ARGS
engine in ("Agents", "Ark") || error("expected Agents or Ark")
source = joinpath(abspath(repo), "Schelling", engine, "Schelling.jl")
load_seconds = @elapsed include(source)
println(stderr, engine, " model and package load (seconds): ", load_seconds)

function run_case(engine, rng, size, population, minimum, radius)
    model = schelling_model(rng, population, (size, size), minimum, radius)
    if engine == "Agents"
        step!(model, 20)
    else
        step!(model, rng, 20)
    end
end

rng_seed = MersenneTwister(42)
next_rng() = Xoshiro(rand(rng_seed, 1:10000))
first_seconds = @elapsed run_case(engine, next_rng(), 40, 1000, 3, 1)
println(stderr, engine, " first simulation after loading (seconds): ", first_seconds)

println("case,sample,nanoseconds")
for (label, size, population, minimum, radius) in [
    ("small", 40, 1000, 3, 1),
    ("large", 100, 8000, 8, 2),
]
    trial = @benchmark run_case($engine, rng, $size, $population, $minimum, $radius) setup=(rng=next_rng()) evals=1 samples=100 seconds=1e6
    for (sample, time) in enumerate(trial.times)
        println(label, ',', sample, ',', round(Int, time))
    end
end
