//! Extended-precision arithmetic for the descriptive statistics modules.
//!
//! A [`Wide`] is a pair of `f64` (about 32 significant digits) with its own
//! binary exponent, so intermediate results neither overflow nor underflow.
//! Logarithms and exponentials are refined to the same precision, which also
//! hides differences between platform math libraries.
use std::cmp::Ordering;
use std::ops::{Add, Div, Mul, Neg, Sub};

/// `(hi + lo) * 2^exp` with `1 <= |hi| < 2`, or all zeros.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Wide {
    hi: f64,
    lo: f64,
    exp: i64,
}

/// Differences this small relative to their operands are rounding noise.
const NOISE: f64 = 1.0 / (1u128 << 98) as f64;

fn two_sum(a: f64, b: f64) -> (f64, f64) {
    let sum = a + b;
    let part = sum - a;
    (sum, (a - (sum - part)) + (b - part))
}

fn quick_two_sum(a: f64, b: f64) -> (f64, f64) {
    let sum = a + b;
    (sum, b - (sum - a))
}

/// `2^n` for an exponent in the normal `f64` range.
fn power_of_two(n: i64) -> f64 {
    debug_assert!((-1022..=1023).contains(&n));
    f64::from_bits(((n + 1023) as u64) << 52)
}

impl Wide {
    pub(crate) const ZERO: Self = Self {
        hi: 0.0,
        lo: 0.0,
        exp: 0,
    };
    pub(crate) const ONE: Self = Self {
        hi: 1.0,
        lo: 0.0,
        exp: 0,
    };
    const LN_2: Self = Self {
        hi: 2.0 * std::f64::consts::LN_2,
        lo: 2.0 * 2.319_046_813_846_299_6e-17,
        exp: -1,
    };

    fn new(hi: f64, lo: f64, exp: i64) -> Self {
        let (hi, lo) = quick_two_sum(hi, lo);
        if hi == 0.0 {
            return Self::ZERO;
        }
        let shift = ((hi.to_bits() >> 52) & 0x7ff) as i64 - 1023;
        let scale = power_of_two(-shift);
        Self {
            hi: hi * scale,
            lo: lo * scale,
            exp: exp + shift,
        }
    }

    /// The exact binary value of a finite number.
    pub(crate) fn exact(value: f64) -> Self {
        if value != 0.0 && value.abs() < f64::MIN_POSITIVE {
            return Self::new(value * power_of_two(100), 0.0, -100);
        }
        Self::new(value, 0.0, 0)
    }

    pub(crate) fn count(value: usize) -> Self {
        Self::exact(value as f64)
    }

    /// The value of the shortest decimal that reads back as `value`, so that
    /// `0.1` means one tenth rather than its nearest binary fraction.
    pub(crate) fn decimal(value: f64) -> Self {
        if value.fract() == 0.0 && value.abs() < 9_007_199_254_740_992.0 {
            return Self::exact(value);
        }
        let (negative, digits, exponent) = decimal_parts(value);
        let high = (digits >> 32) as f64 * power_of_two(32);
        let low = (digits & 0xffff_ffff) as f64;
        let mantissa = Self::new(high, low, 0);
        let mut power = Self::ONE;
        let mut base = Self::exact(10.0);
        let mut left = exponent.unsigned_abs();
        while left > 0 {
            if left & 1 == 1 {
                power = power * base;
            }
            base = base * base;
            left >>= 1;
        }
        let result = if exponent < 0 {
            mantissa / power
        } else {
            mantissa * power
        };
        if negative { -result } else { result }
    }

    pub(crate) fn is_zero(self) -> bool {
        self.hi == 0.0
    }

    pub(crate) fn is_positive(self) -> bool {
        self.hi > 0.0
    }

    /// `None` when the value overflows, or is nonzero but rounds to zero.
    pub(crate) fn to_f64(self) -> Option<f64> {
        let value = self.approximate();
        (value.is_finite() && (value != 0.0 || self.is_zero())).then_some(value)
    }

    fn approximate(self) -> f64 {
        match self.exp {
            1024.. => self.hi * f64::INFINITY,
            -1022..=1023 => self.hi * power_of_two(self.exp),
            -1100..=-1023 => self.hi * power_of_two(self.exp + 200) * power_of_two(-200),
            _ => self.hi * 0.0,
        }
    }

    pub(crate) fn abs(self) -> Self {
        if self.hi < 0.0 { -self } else { self }
    }

    pub(crate) fn max(self, other: Self) -> Self {
        if self < other { other } else { self }
    }

    pub(crate) fn min(self, other: Self) -> Self {
        if other < self { other } else { self }
    }

    pub(crate) fn half(self) -> Self {
        self.scaled(-1)
    }

    fn scaled(self, power: i64) -> Self {
        if self.is_zero() {
            return self;
        }
        Self {
            exp: self.exp + power,
            ..self
        }
    }

    /// `self - other`, or exactly zero when they agree to within rounding.
    pub(crate) fn minus(self, other: Self) -> Self {
        let difference = self - other;
        if difference.abs() <= self.abs().max(other.abs()) * Self::exact(NOISE) {
            return Self::ZERO;
        }
        difference
    }

    pub(crate) fn sqrt(self) -> Self {
        if !self.is_positive() {
            return Self::ZERO;
        }
        let odd = self.exp.rem_euclid(2);
        let value = Self { exp: odd, ..self };
        let root = Self::exact(value.approximate().sqrt());
        let refined = root + (value - root * root) / root.scaled(1);
        refined.scaled((self.exp - odd) / 2)
    }

    /// Natural logarithm of a positive value.
    pub(crate) fn ln(self) -> Self {
        let shift = self.exp + i64::from(self.hi > std::f64::consts::SQRT_2);
        let value = self.scaled(-shift);
        let offset = value - Self::ONE;
        let log = if offset.approximate().abs() < 0.015_625 {
            ln_1p_series(offset)
        } else {
            let guess = Self::exact(value.approximate().ln());
            let power = guess.exp();
            guess + ((value - power) / (value + power)).scaled(1)
        };
        log + Self::exact(shift as f64) * Self::LN_2
    }

    /// `ln(1 + self)`, accurate for small arguments.
    pub(crate) fn ln_1p(self) -> Self {
        if self.approximate().abs() < 0.015_625 {
            ln_1p_series(self)
        } else {
            (Self::ONE + self).ln()
        }
    }

    /// `ln(self / other)` of positive values, accurate when they are close.
    pub(crate) fn ln_ratio(self, other: Self) -> Self {
        (self.minus(other) / other).near(self, other)
    }

    fn near(self, value: Self, other: Self) -> Self {
        if self.approximate().abs() < 0.015_625 {
            ln_1p_series(self)
        } else {
            (value / other).ln()
        }
    }

    pub(crate) fn exp(self) -> Self {
        let turns = (self.approximate() / std::f64::consts::LN_2).round();
        let rest = self - Self::exact(turns) * Self::LN_2;
        (Self::ONE + exp_m1_reduced(rest)).scaled(turns as i64)
    }

    /// `exp(self) - 1`, accurate for small arguments.
    pub(crate) fn exp_m1(self) -> Self {
        if self.approximate().abs() < 0.35 {
            exp_m1_reduced(self)
        } else {
            self.exp() - Self::ONE
        }
    }

    /// `self^power` of a positive value.
    pub(crate) fn pow(self, power: Self) -> Self {
        if power.is_zero() {
            Self::ONE
        } else if power == Self::ONE {
            self
        } else if power == Self::exact(2.0) {
            self * self
        } else {
            (self.ln() * power).exp()
        }
    }
}

/// A sum of signed terms that is exactly zero when the terms cancel to within
/// rounding, as `0.1 + 0.2 - 0.3` does.
#[derive(Clone, Copy)]
pub(crate) struct SignedSum {
    sum: Wide,
    size: Wide,
}

impl SignedSum {
    pub(crate) const EMPTY: Self = Self {
        sum: Wide::ZERO,
        size: Wide::ZERO,
    };

    pub(crate) fn add(&mut self, term: Wide) {
        self.sum = self.sum + term;
        self.size = self.size + term.abs();
    }

    pub(crate) fn value(self) -> Wide {
        if self.sum.abs() <= self.size * Wide::exact(NOISE) {
            Wide::ZERO
        } else {
            self.sum
        }
    }

    pub(crate) fn of(terms: impl IntoIterator<Item = Wide>) -> Wide {
        let mut sum = Self::EMPTY;
        for term in terms {
            sum.add(term);
        }
        sum.value()
    }
}

/// Sign, digits and power of ten of the shortest decimal form.
fn decimal_parts(value: f64) -> (bool, u64, i32) {
    let text = format!("{:e}", value.abs());
    let (mantissa, exponent) = text.split_once('e').unwrap_or((&text, "0"));
    let fraction = mantissa.split_once('.').map_or(0, |(_, part)| part.len());
    let digits = mantissa
        .bytes()
        .filter(u8::is_ascii_digit)
        .fold(0, |all, digit| all * 10 + u64::from(digit - b'0'));
    let exponent: i32 = exponent.parse().unwrap_or(0);
    (value < 0.0, digits, exponent - fraction as i32)
}

/// Whole and fractional part of `fraction * count` for a decimal fraction in
/// `[0, 1]`, so that `0.1 * 30` is exactly 3.
pub(crate) fn split_position(fraction: f64, count: usize) -> (usize, Wide) {
    let (_, digits, exponent) = decimal_parts(fraction);
    let product = u128::from(digits) * count as u128;
    if exponent < -38 {
        // At most 2e17 / 1e39 of an element per element: never a whole one.
        return (0, Wide::decimal(fraction) * Wide::count(count));
    }
    let scale = 10u128.pow(exponent.unsigned_abs());
    let rest = product % scale;
    let (high, low) = ((rest >> 64) as u64, rest as u64);
    let rest = whole(high).scaled(64) + whole(low);
    (
        (product / scale) as usize,
        rest / Wide::decimal(10.0).pow_whole(exponent.unsigned_abs()),
    )
}

fn whole(value: u64) -> Wide {
    Wide::new(
        (value >> 32) as f64 * power_of_two(32),
        (value & 0xffff_ffff) as f64,
        0,
    )
}

fn ln_1p_series(offset: Wide) -> Wide {
    // ln(1 + d) = 2 atanh(d / (2 + d))
    let ratio = offset / (Wide::exact(2.0) + offset);
    let square = ratio * ratio;
    let mut sum = Wide::ZERO;
    for odd in (1..=17).rev().step_by(2) {
        sum = sum * square + Wide::ONE / Wide::count(odd);
    }
    (sum * ratio).scaled(1)
}

/// `exp(x) - 1` for `|x| <= 0.35`.
fn exp_m1_reduced(value: Wide) -> Wide {
    let small = value.scaled(-6);
    let mut sum = Wide::ONE;
    for divisor in (2..=13).rev() {
        sum = Wide::ONE + sum * small / Wide::count(divisor);
    }
    let mut result = sum * small;
    for _ in 0..6 {
        result = result.scaled(1) + result * result;
    }
    result
}

impl Wide {
    fn pow_whole(self, power: u32) -> Self {
        (0..power).fold(Self::ONE, |all, _| all * self)
    }
}

impl Neg for Wide {
    type Output = Self;
    fn neg(self) -> Self {
        if self.is_zero() {
            return self; // no negative zero
        }
        Self {
            hi: -self.hi,
            lo: -self.lo,
            exp: self.exp,
        }
    }
}

impl Add for Wide {
    type Output = Self;
    fn add(self, other: Self) -> Self {
        if self.is_zero() {
            return other;
        }
        if other.is_zero() {
            return self;
        }
        let (large, small) = if self.exp >= other.exp {
            (self, other)
        } else {
            (other, self)
        };
        let gap = large.exp - small.exp;
        if gap > 220 {
            return large;
        }
        let scale = power_of_two(-gap);
        let (sum, error) = two_sum(large.hi, small.hi * scale);
        let (low, low_error) = two_sum(large.lo, small.lo * scale);
        let (sum, error) = quick_two_sum(sum, error + low);
        Self::new(sum, error + low_error, large.exp)
    }
}

impl Sub for Wide {
    type Output = Self;
    fn sub(self, other: Self) -> Self {
        self + -other
    }
}

impl Mul for Wide {
    type Output = Self;
    fn mul(self, other: Self) -> Self {
        let product = self.hi * other.hi;
        let error = self.hi.mul_add(other.hi, -product);
        let cross = self.hi * other.lo + self.lo * other.hi;
        Self::new(product, error + cross, self.exp + other.exp)
    }
}

impl Div for Wide {
    type Output = Self;
    fn div(self, other: Self) -> Self {
        debug_assert!(!other.is_zero());
        if self.is_zero() {
            return self;
        }
        let divisor = Self { exp: 0, ..other };
        let mut rest = Self { exp: 0, ..self };
        let mut quotient = Self::ZERO;
        for _ in 0..3 {
            let digit = Self::exact(rest.approximate() / divisor.hi);
            quotient = quotient + digit;
            rest = rest - divisor * digit;
        }
        quotient.scaled(self.exp - other.exp)
    }
}

impl PartialEq for Wide {
    fn eq(&self, other: &Self) -> bool {
        self.partial_cmp(other) == Some(Ordering::Equal)
    }
}

impl PartialOrd for Wide {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        (*self - *other).hi.partial_cmp(&0.0)
    }
}

impl std::iter::Sum for Wide {
    fn sum<I: Iterator<Item = Self>>(values: I) -> Self {
        values.fold(Self::ZERO, Add::add)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn close(left: Wide, right: Wide) {
        let error = ((left - right) / right).approximate().abs();
        assert!(error < 1e-29, "{left:?} != {right:?} ({error:e})");
    }

    #[test]
    fn inverse_functions_agree_to_thirty_digits() {
        for value in [1e-300, 0.3, 0.99, 1.0001, 1.4, 1.5, 2.0, 7.0, 1e100] {
            let x = Wide::decimal(value);
            close(x.ln().exp(), x);
            close(x.sqrt() * x.sqrt(), x);
            close((x / Wide::exact(3.0)) * Wide::exact(3.0), x);
        }
        for value in [-0.3, -1e-20, 1e-20, 1e-5, 0.01, 0.2, 3.0] {
            let x = Wide::decimal(value);
            close(x.exp_m1().ln_1p(), x);
        }
    }

    #[test]
    fn known_digits() {
        // ln 10 and e split into an f64 and the next 16 digits.
        close(
            Wide::exact(10.0).ln(),
            Wide::exact(std::f64::consts::LN_10) + Wide::exact(-2.170_756_223_382_249_4e-16),
        );
        close(
            Wide::ONE.exp(),
            Wide::exact(std::f64::consts::E) + Wide::exact(1.445_646_891_729_250_2e-16),
        );
    }

    #[test]
    fn decimals_mean_what_they_print() {
        let sum = Wide::decimal(0.1) + Wide::decimal(0.2);
        assert!(sum.minus(Wide::decimal(0.3)).is_zero());
        assert!(SignedSum::of([0.1, 0.2, -0.3].map(Wide::decimal)).is_zero());
        assert_eq!(split_position(0.1, 30).0, 3);
        assert!(split_position(0.1, 30).1.is_zero());
        assert_eq!(split_position(0.29, 100).0, 29);
        assert_eq!(split_position(1.0, 7).0, 7);
        assert_eq!(split_position(5e-324, 10_000).0, 0);
    }

    #[test]
    fn range_exceeds_f64() {
        let tiny = Wide::decimal(5e-324) / Wide::decimal(1e100);
        assert!(!tiny.is_zero());
        assert_eq!(tiny.to_f64(), None);
        assert_eq!(Wide::decimal(5e-324).to_f64(), Some(5e-324));
        assert_eq!(Wide::decimal(f64::MAX).to_f64(), Some(f64::MAX));
        let huge = Wide::decimal(1e300) * Wide::decimal(1e300);
        assert_eq!(huge.to_f64(), None);
        assert_eq!(huge.sqrt().to_f64(), Some(1e300));
        assert!((-Wide::ZERO).to_f64().unwrap().is_sign_positive());
    }
}
