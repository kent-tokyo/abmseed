use super::*;
use abmseed_games::{Game, Matrix, Strategy};
type Row = ([bool; 2], [bool; 2], [i32; 2]);
#[pyfunction]
fn _play(
    py: Python<'_>,
    matrix: Matrix,
    players: [String; 2],
    rounds: u32,
    seed: u64,
    noise: f64,
) -> PyResult<Vec<Row>> {
    if rounds > 1_000_000 {
        return Err(PyValueError::new_err("history exceeds one million rounds"));
    }
    let pair = [value(players[0].parse())?, value(players[1].parse())?];
    py.detach(move || {
        Ok(value(
            Game {
                matrix,
                rounds,
                seed,
                noise,
            }
            .play(pair),
        )?
        .map(|r| (r.intended, r.played, r.scores))
        .collect())
    })
}
#[pyfunction]
fn _tournament(
    py: Python<'_>,
    matrix: Matrix,
    players: Vec<String>,
    rounds: u32,
    seed: u64,
    noise: f64,
) -> PyResult<Vec<i128>> {
    let entries = players
        .iter()
        .map(|s| value(s.parse()))
        .collect::<PyResult<Vec<Strategy>>>()?;
    py.detach(move || {
        value(
            Game {
                matrix,
                rounds,
                seed,
                noise,
            }
            .tournament(&entries),
        )
    })
}
pub fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(_play, module)?)?;
    module.add_function(wrap_pyfunction!(_tournament, module)?)?;
    module.add("_PD", abmseed_games::PRISONERS_DILEMMA)?;
    module.add("_CHICKEN", abmseed_games::CHICKEN)?;
    module.add("_STAG", abmseed_games::STAG_HUNT)?;
    module.add("_PENNIES", abmseed_games::MATCHING_PENNIES)?;
    Ok(())
}
