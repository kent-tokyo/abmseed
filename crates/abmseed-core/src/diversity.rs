//! Diversity and compositional dissimilarity for nonnegative abundances.
//!
//! Two-vector functions need the same categories in the same positions. Every
//! function returns `Err` for invalid input and `Ok(None)` when the measure is
//! undefined, infinite, or too small for an `f64`. Abundances are at most
//! `1e100`, are read as the decimals they print as, and intermediates carry
//! about 32 digits.
use crate::wide::Wide;

type Measure = Result<Option<f64>, &'static str>;

struct Abundances {
    values: Vec<Wide>,
    total: Wide,
}

/// A positive relative abundance and its logarithm.
struct Share {
    value: Wide,
    log: Wide,
    /// One minus the share, without cancellation.
    rest: Wide,
}

impl Abundances {
    fn new(values: &[f64]) -> Result<Self, &'static str> {
        if values.is_empty() {
            return Err("expected at least one abundance");
        }
        if values.iter().any(|v| !(0.0..=1e100).contains(v)) {
            return Err("abundances must be finite, nonnegative and at most 1e100");
        }
        let values: Vec<_> = values.iter().copied().map(Wide::decimal).collect();
        // Adding from small to large keeps the total independent of order.
        let mut sorted = values.clone();
        sorted.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        let total = sorted.into_iter().sum();
        Ok(Self { values, total })
    }

    fn counts(values: &[f64]) -> Result<Self, &'static str> {
        let result = Self::new(values)?;
        if values.iter().any(|v| v.fract() != 0.0) || result.total > Wide::exact(1e12) {
            return Err("estimator requires integer counts totaling at most 1e12");
        }
        Ok(result)
    }

    fn richness(&self) -> usize {
        self.values.iter().filter(|v| v.is_positive()).count()
    }

    fn is_empty(&self) -> bool {
        self.total.is_zero()
    }

    fn relative(&self) -> Option<Vec<Wide>> {
        (!self.is_empty()).then(|| self.values.iter().map(|&v| v / self.total).collect())
    }

    /// Positive shares from small to large; `None` for an empty population.
    fn shares(&self) -> Option<Vec<Share>> {
        if self.is_empty() {
            return None;
        }
        let mut positive = self.values.to_vec();
        positive.retain(|v| v.is_positive());
        positive.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        let last = positive.len() - 1;
        let others: Wide = positive[..last].iter().copied().sum();
        Some(
            positive
                .iter()
                .enumerate()
                .map(|(i, &v)| {
                    let value = v / self.total;
                    if i == last {
                        // Only the largest share can be close to one.
                        let rest = others / self.total;
                        let log = if value < Wide::exact(0.5) {
                            value.ln()
                        } else {
                            (-rest).ln_1p()
                        };
                        Share { value, log, rest }
                    } else {
                        Share {
                            value,
                            log: value.ln(),
                            rest: Wide::ONE - value,
                        }
                    }
                })
                .collect(),
        )
    }

    fn entropy(&self) -> Option<Wide> {
        let shares = self.shares()?;
        Some(-shares.iter().map(|s| s.value * s.log).sum::<Wide>())
    }

    fn concentration(&self) -> Option<Wide> {
        let shares = self.shares()?;
        Some(shares.iter().map(|s| s.value * s.value).sum())
    }

    fn largest(&self) -> Option<Wide> {
        let shares = self.shares()?;
        shares.last().map(|s| s.value)
    }

    fn renyi(&self, order: f64) -> Option<Wide> {
        if order == 1.0 {
            return self.entropy();
        }
        let shares = self.shares()?;
        let excess = Wide::decimal(order) - Wide::ONE;
        let change = power_change(&shares, excess);
        let log = if change < Wide::exact(-0.5) {
            // Mostly cancelled: add the powers themselves instead.
            let power = Wide::decimal(order);
            shares
                .iter()
                .map(|s| (power * s.log).exp())
                .sum::<Wide>()
                .ln()
        } else {
            change.ln_1p()
        };
        Some(-(log / excess))
    }
}

/// `sum(p^(1 + excess)) - 1`, accurate for orders near one.
fn power_change(shares: &[Share], excess: Wide) -> Wide {
    shares
        .iter()
        .map(|s| s.value * (excess * s.log).exp_m1())
        .sum()
}

fn out(value: Option<Wide>) -> Measure {
    Ok(value.and_then(Wide::to_f64))
}

fn check_order(order: f64) -> Result<(), &'static str> {
    if (0.0..=10.0).contains(&order) {
        Ok(())
    } else {
        Err("order must be in [0, 10]")
    }
}

/// `numerator / denominator`, or `None` for a zero denominator.
fn ratio(numerator: Wide, denominator: Wide) -> Option<Wide> {
    (!denominator.is_zero()).then(|| numerator / denominator)
}

/// Number of categories with positive abundance.
pub fn richness(values: &[f64]) -> Result<usize, &'static str> {
    Ok(Abundances::new(values)?.richness())
}

/// Abundances normalized to sum to one; `None` for an empty population.
///
/// An entry is `None` when it is positive but too small for an `f64`.
pub fn relative_abundances(values: &[f64]) -> Result<Option<Vec<Option<f64>>>, &'static str> {
    let relative = Abundances::new(values)?.relative();
    Ok(relative.map(|shares| shares.into_iter().map(Wide::to_f64).collect()))
}

/// Shannon entropy in nats.
pub fn shannon_entropy(values: &[f64]) -> Measure {
    out(Abundances::new(values)?.entropy())
}

/// Exponential of the Shannon entropy.
pub fn shannon_effective(values: &[f64]) -> Measure {
    out(Abundances::new(values)?.entropy().map(Wide::exp))
}

/// Shannon entropy divided by log richness; undefined below two categories.
pub fn pielou_evenness(values: &[f64]) -> Measure {
    let data = Abundances::new(values)?;
    let richness = data.richness();
    if richness < 2 {
        return Ok(None);
    }
    out(data.entropy().map(|h| h / Wide::count(richness).ln()))
}

/// Sum of squared relative abundances.
pub fn simpson_concentration(values: &[f64]) -> Measure {
    out(Abundances::new(values)?.concentration())
}

/// One minus the Simpson concentration.
pub fn gini_simpson(values: &[f64]) -> Measure {
    let shares = Abundances::new(values)?.shares();
    out(shares.map(|shares| shares.iter().map(|s| s.value * s.rest).sum()))
}

/// Reciprocal Simpson concentration.
pub fn inverse_simpson(values: &[f64]) -> Measure {
    out(Abundances::new(values)?
        .concentration()
        .map(|c| Wide::ONE / c))
}

/// Largest relative abundance.
pub fn berger_parker(values: &[f64]) -> Measure {
    out(Abundances::new(values)?.largest())
}

/// Reciprocal of the largest relative abundance.
pub fn inverse_berger_parker(values: &[f64]) -> Measure {
    out(Abundances::new(values)?.largest().map(|p| Wide::ONE / p))
}

/// Hill number (effective category count) of order `[0, 10]`.
pub fn hill_number(values: &[f64], order: f64) -> Measure {
    let data = Abundances::new(values)?;
    check_order(order)?;
    if order == 0.0 && !data.is_empty() {
        return Ok(Some(data.richness() as f64));
    }
    out(data.renyi(order).map(Wide::exp))
}

/// Renyi entropy of order `[0, 10]`; order one is the Shannon entropy.
pub fn renyi_entropy(values: &[f64], order: f64) -> Measure {
    let data = Abundances::new(values)?;
    check_order(order)?;
    if order == 0.0 && !data.is_empty() {
        return out(Some(Wide::count(data.richness()).ln()));
    }
    out(data.renyi(order))
}

/// Tsallis entropy of order `[0, 10]`; order one is the Shannon entropy.
pub fn tsallis_entropy(values: &[f64], order: f64) -> Measure {
    let data = Abundances::new(values)?;
    check_order(order)?;
    if order == 0.0 && !data.is_empty() {
        return Ok(Some((data.richness() - 1) as f64));
    }
    if order == 1.0 {
        return out(data.entropy());
    }
    let excess = Wide::decimal(order) - Wide::ONE;
    out(data
        .shares()
        .map(|shares| -(power_change(&shares, excess) / excess)))
}

/// `(richness - 1) / ln(total)` for integer counts.
pub fn margalef_index(values: &[f64]) -> Measure {
    let data = Abundances::counts(values)?;
    if data.total <= Wide::ONE {
        return Ok(None);
    }
    out(Some(Wide::count(data.richness() - 1) / data.total.ln()))
}

/// `richness / sqrt(total)` for integer counts.
pub fn menhinick_index(values: &[f64]) -> Measure {
    let data = Abundances::counts(values)?;
    out(ratio(Wide::count(data.richness()), data.total.sqrt()))
}

/// Gini-Simpson index with finite-sample correction, for integer counts.
pub fn unbiased_gini_simpson(values: &[f64]) -> Measure {
    let data = Abundances::counts(values)?;
    let different: Wide = data.values.iter().map(|&v| v * (data.total - v)).sum();
    out(ratio(different, data.total * (data.total - Wide::ONE)).filter(|_| !data.is_empty()))
}

/// Shannon entropy plus `(richness - 1) / (2 * total)`, for integer counts.
pub fn miller_madow_entropy(values: &[f64]) -> Measure {
    let data = Abundances::counts(values)?;
    out(data
        .entropy()
        .map(|h| h + (Wide::count(data.richness() - 1) / data.total).half()))
}

/// Chao1 richness estimate from singleton and doubleton categories.
pub fn chao1(values: &[f64]) -> Measure {
    let data = Abundances::counts(values)?;
    if data.is_empty() {
        return Ok(None);
    }
    let having = |count: f64| values.iter().filter(|&&v| v == count).count();
    let (singles, doubles) = (having(1.0), having(2.0));
    let extra = if doubles > 0 {
        Wide::count(singles * singles) / Wide::count(2 * doubles)
    } else {
        Wide::count(singles * singles.saturating_sub(1)).half()
    };
    out(Some(Wide::count(data.richness()) + extra))
}

fn pair(left: &[f64], right: &[f64]) -> Result<(Abundances, Abundances), &'static str> {
    let pair = (Abundances::new(left)?, Abundances::new(right)?);
    if left.len() != right.len() {
        return Err("category vectors must have equal lengths");
    }
    Ok(pair)
}

/// Relative abundances per category, unless either population is empty.
fn composition(left: &[f64], right: &[f64]) -> Result<Option<Vec<(Wide, Wide)>>, &'static str> {
    let (a, b) = pair(left, right)?;
    Ok(a.relative()
        .zip(b.relative())
        .map(|(p, q)| p.into_iter().zip(q).collect()))
}

/// Number of categories present in both vectors.
pub fn shared_richness(left: &[f64], right: &[f64]) -> Result<usize, &'static str> {
    pair(left, right)?;
    let both = |&(&x, &y): &(&f64, &f64)| x > 0.0 && y > 0.0;
    Ok(left.iter().zip(right).filter(both).count())
}

/// Shared categories divided by categories present in either vector.
pub fn jaccard_similarity(left: &[f64], right: &[f64]) -> Measure {
    let shared = shared_richness(left, right)?;
    let union = richness(left)? + richness(right)? - shared;
    out(ratio(Wide::count(shared), Wide::count(union)))
}

/// Twice the shared richness divided by the sum of richnesses.
pub fn sorensen_similarity(left: &[f64], right: &[f64]) -> Measure {
    let shared = shared_richness(left, right)?;
    let total = richness(left)? + richness(right)?;
    out(ratio(Wide::count(2 * shared), Wide::count(total)))
}

/// Absolute abundance differences divided by the total of both vectors.
pub fn bray_curtis(left: &[f64], right: &[f64]) -> Measure {
    let (a, b) = pair(left, right)?;
    let gaps = a.values.iter().zip(&b.values).map(|(&x, &y)| (x - y).abs());
    out(ratio(gaps.sum(), a.total + b.total))
}

/// Hellinger distance between relative abundances, in `[0, 1]`.
pub fn hellinger_distance(left: &[f64], right: &[f64]) -> Measure {
    out(composition(left, right)?.map(|shares| {
        let squares: Wide = shares
            .into_iter()
            .map(|(p, q)| {
                let gap = p.minus(q);
                if gap.is_zero() {
                    return gap;
                }
                let root = gap / (p.sqrt() + q.sqrt());
                root * root
            })
            .sum();
        squares.half().sqrt()
    }))
}

fn jensen_shannon(left: &[f64], right: &[f64]) -> Result<Option<Wide>, &'static str> {
    let Some(shares) = composition(left, right)? else {
        return Ok(None);
    };
    let sum: Wide = shares
        .into_iter()
        .map(|(p, q)| {
            let gap = p.minus(q).abs();
            if gap.is_zero() {
                return gap;
            }
            // With m the midpoint and t = |p - q| / (p + q), the two terms are
            // m * ((1 + t) ln(1 + t) + (1 - t) ln(1 - t)).
            let (high, low) = (p.max(q), p.min(q));
            let middle = (p + q).half();
            let offset = gap / (p + q);
            let mut term = high * offset.ln_1p();
            if low.is_positive() {
                let log = if offset < Wide::exact(0.5) {
                    (-offset).ln_1p()
                } else {
                    (low / middle).ln()
                };
                term = term + low * log;
            }
            term
        })
        .sum();
    Ok(Some(sum.half().max(Wide::ZERO)))
}

/// Jensen-Shannon divergence in nats.
pub fn jensen_shannon_divergence(left: &[f64], right: &[f64]) -> Measure {
    out(jensen_shannon(left, right)?)
}

/// Square root of the Jensen-Shannon divergence.
pub fn jensen_shannon_distance(left: &[f64], right: &[f64]) -> Measure {
    out(jensen_shannon(left, right)?.map(Wide::sqrt))
}

/// Divergence `left || right` in nats; `None` when it is infinite.
pub fn kullback_leibler(left: &[f64], right: &[f64]) -> Measure {
    let Some(shares) = composition(left, right)? else {
        return Ok(None);
    };
    if shares.iter().any(|(p, q)| p.is_positive() && q.is_zero()) {
        return Ok(None);
    }
    // Subtracting p - q, which adds up to zero, makes each term nonnegative.
    let sum: Wide = shares
        .into_iter()
        .map(|(p, q)| {
            if p.is_zero() {
                q
            } else {
                p * p.ln_ratio(q) - p.minus(q)
            }
        })
        .sum();
    out(Some(sum.max(Wide::ZERO)))
}

/// Sum of the smaller relative abundance in each category.
pub fn overlap_coefficient(left: &[f64], right: &[f64]) -> Measure {
    let shares = composition(left, right)?;
    out(shares.map(|shares| shares.into_iter().map(|(p, q)| p.min(q)).sum()))
}

/// Cosine similarity of the abundance vectors.
pub fn cosine_similarity(left: &[f64], right: &[f64]) -> Measure {
    let (a, b) = pair(left, right)?;
    let dot = |x: &Abundances, y: &Abundances| -> Wide {
        x.values.iter().zip(&y.values).map(|(&x, &y)| x * y).sum()
    };
    let scale = (dot(&a, &a) * dot(&b, &b)).sqrt();
    out(ratio(dot(&a, &b), scale).map(|value| value.min(Wide::ONE)))
}

/// Euclidean distance between centered log-ratio compositions.
///
/// Every abundance must be positive; no pseudocount is added.
pub fn aitchison_distance(left: &[f64], right: &[f64]) -> Measure {
    let (a, b) = pair(left, right)?;
    if a.values.iter().chain(&b.values).any(|v| v.is_zero()) {
        return Err("Aitchison distance requires strictly positive abundances");
    }
    let logs: Vec<_> = a
        .values
        .iter()
        .zip(&b.values)
        .map(|(&x, &y)| x.ln_ratio(y))
        .collect();
    let center = logs.iter().copied().sum::<Wide>() / Wide::count(logs.len());
    let squares: Wide = logs
        .into_iter()
        .map(|log| {
            let gap = log.minus(center);
            gap * gap
        })
        .sum();
    out(Some(squares.sqrt()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn textbook_values() {
        assert_eq!(richness(&[1.0, 0.0, 3.0]), Ok(2));
        assert_eq!(shannon_effective(&[1.0, 1.0]), Ok(Some(2.0)));
        assert_eq!(gini_simpson(&[1.0, 3.0]), Ok(Some(0.375)));
        assert_eq!(hill_number(&[1.0, 3.0], 2.0), Ok(Some(1.6)));
        assert_eq!(tsallis_entropy(&[1.0, 1.0], 2.0), Ok(Some(0.5)));
        assert_eq!(chao1(&[1.0, 1.0, 2.0]), Ok(Some(5.0)));
        assert_eq!(hellinger_distance(&[1.0, 0.0], &[0.0, 1.0]), Ok(Some(1.0)));
        assert_eq!(kullback_leibler(&[1.0, 0.0], &[0.0, 1.0]), Ok(None));
        assert_eq!(
            jensen_shannon_divergence(&[1.0, 0.0], &[0.0, 1.0]),
            Ok(Some(std::f64::consts::LN_2))
        );
    }

    #[test]
    fn a_dominant_category_does_not_cancel() {
        // (1 + ln 1e100) * 1e-100 to leading order.
        let expected = (1.0 + 100.0 * std::f64::consts::LN_10) * 1e-100;
        let entropy = shannon_entropy(&[1e100, 1.0]).unwrap().unwrap();
        assert!((entropy / expected - 1.0).abs() < 1e-14);
        assert_eq!(gini_simpson(&[1e100, 1.0]), Ok(Some(2e-100)));
        // Order close to one tends to the Shannon entropy.
        let near = renyi_entropy(&[1.0, 3.0], 1.0 + f64::EPSILON);
        let limit = shannon_entropy(&[1.0, 3.0]);
        assert!((near.unwrap().unwrap() - limit.unwrap().unwrap()).abs() < 1e-15);
    }

    #[test]
    fn equal_compositions_have_zero_distance() {
        let (a, b) = ([0.1, 0.2, 0.4], [3.0, 6.0, 12.0]);
        for distance in [
            hellinger_distance,
            jensen_shannon_distance,
            kullback_leibler,
            aitchison_distance,
        ] {
            assert_eq!(distance(&a, &b), Ok(Some(0.0)));
        }
    }

    #[test]
    fn rejects_invalid_input() {
        assert!(richness(&[]).is_err());
        assert!(richness(&[-1.0]).is_err());
        assert!(hill_number(&[1.0], 11.0).is_err());
        assert!(chao1(&[1.5]).is_err());
        assert!(chao1(&[1e12, 1.0]).is_err());
        assert!(bray_curtis(&[1.0], &[1.0, 2.0]).is_err());
        assert!(aitchison_distance(&[1.0, 0.0], &[1.0, 1.0]).is_err());
    }
}
