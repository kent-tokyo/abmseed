//! Import of transaction-price CSV files in the layout of Japan's MLIT
//! real-estate transaction price data (不動産取引価格情報).
use std::collections::BTreeMap;

use abmseed_calibration::{Normalization, TargetSeries, TargetSet};

/// Split one CSV line, honouring double quotes.
fn fields(line: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut field = String::new();
    let mut quoted = false;
    let mut chars = line.chars().peekable();
    while let Some(c) = chars.next() {
        match c {
            '"' if quoted && chars.peek() == Some(&'"') => {
                field.push('"');
                chars.next();
            }
            '"' => quoted = !quoted,
            ',' if !quoted => out.push(std::mem::take(&mut field)),
            _ => field.push(c),
        }
    }
    out.push(field);
    out
}

/// Parse a period such as `2024年第1四半期` into (year, quarter).
pub fn quarter(text: &str) -> Option<(u32, u32)> {
    let (year, rest) = text.trim().split_once('年')?;
    let digit = rest
        .chars()
        .find(|c| c.is_ascii_digit() || ('１'..='４').contains(c))?;
    let q = match digit {
        '１' => 1,
        '２' => 2,
        '３' => 3,
        '４' => 4,
        d => d.to_digit(10)?,
    };
    (1..=4)
        .contains(&q)
        .then_some((year.trim().parse().ok()?, q))
}

fn number(text: &str) -> Option<f64> {
    let cleaned: String = text
        .chars()
        .filter(|c| c.is_ascii_digit() || *c == '.')
        .collect();
    if cleaned.is_empty() || cleaned.len() != text.trim().replace(',', "").len() {
        return None;
    }
    cleaned.parse().ok()
}

/// Columns looked up by header name.
pub struct Columns<'a> {
    pub kind: &'a str,
    pub municipality: &'a str,
    pub price: &'a str,
    pub area: &'a str,
    pub period: &'a str,
}

/// Header names of the MLIT CSV download. Check them against your file:
/// the source has changed its layout before.
pub const DEFAULT_COLUMNS: Columns<'static> = Columns {
    kind: "種類",
    municipality: "市区町村名",
    price: "取引価格（総額）",
    area: "面積（㎡）",
    period: "取引時期",
};

/// Summary of an import, to check what was skipped.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct ImportReport {
    pub rows: usize,
    pub used: usize,
    pub other_kind: usize,
    pub unmapped_region: usize,
    pub unparsed: usize,
}

/// Quarterly `{region}.price_index` targets: the median price per
/// square metre of rows of `kind` (for example `中古マンション等`),
/// times `typical_area_m2`, so the series is the price of a typical
/// unit like the model's index. `region_of` maps a municipality name to
/// a model region (`None` drops the row). Period 0 is
/// `start` = (year, quarter), with the quarter in 1..=4. `typical_area_m2`
/// must be a positive finite number. Rows whose price or area is not a
/// positive finite number are counted as unparsed. The input must be UTF-8; convert
/// Shift_JIS downloads first (for example with `iconv -f SHIFT_JIS`).
pub fn price_index_targets(
    csv: &str,
    columns: &Columns,
    kind: &str,
    region_of: impl Fn(&str) -> Option<String>,
    typical_area_m2: f64,
    start: (u32, u32),
) -> Result<(TargetSet, ImportReport), String> {
    if !(typical_area_m2.is_finite() && typical_area_m2 > 0.0) {
        return Err("typical_area_m2 must be a positive finite number".into());
    }
    if !(1..=4).contains(&start.1) {
        return Err("start quarter must be 1, 2, 3 or 4".into());
    }
    let start_index = i64::from(start.0) * 4 + i64::from(start.1);
    let mut lines = csv.lines().filter(|l| !l.trim().is_empty());
    let header = fields(
        lines
            .next()
            .ok_or("empty CSV")?
            .trim_start_matches('\u{feff}'),
    );
    let find = |name: &str| {
        header
            .iter()
            .position(|h| h.trim() == name)
            .ok_or_else(|| format!("missing column {name}"))
    };
    let (k, m, p, a, t) = (
        find(columns.kind)?,
        find(columns.municipality)?,
        find(columns.price)?,
        find(columns.area)?,
        find(columns.period)?,
    );
    let mut report = ImportReport::default();
    let mut groups: BTreeMap<(String, u64), Vec<f64>> = BTreeMap::new();
    for line in lines {
        report.rows += 1;
        let f = fields(line);
        let get = |i: usize| f.get(i).map_or("", |s| s.trim());
        if get(k) != kind {
            report.other_kind += 1;
            continue;
        }
        let Some(region) = region_of(get(m)) else {
            report.unmapped_region += 1;
            continue;
        };
        let parsed = (number(get(p)), number(get(a)), quarter(get(t)));
        let (Some(price), Some(area), Some((year, q))) = parsed else {
            report.unparsed += 1;
            continue;
        };
        let index = i64::from(year) * 4 + i64::from(q) - start_index;
        let unit_price = price / area;
        // A digit string too long for f64 parses as infinity.
        if !(area.is_finite() && unit_price.is_finite() && unit_price > 0.0) || index < 0 {
            report.unparsed += 1;
            continue;
        }
        groups
            .entry((region, index as u64))
            .or_default()
            .push(unit_price);
        report.used += 1;
    }
    let mut set = TargetSet::default();
    for ((region, period), mut unit_prices) in groups {
        unit_prices.sort_by(f64::total_cmp);
        let n = unit_prices.len();
        let median = if n % 2 == 1 {
            unit_prices[n / 2]
        } else {
            (unit_prices[n / 2 - 1] + unit_prices[n / 2]) / 2.0
        };
        let value = median * typical_area_m2;
        if !value.is_finite() {
            return Err(format!(
                "{region}.price_index is not finite in period {period}"
            ));
        }
        set.series
            .entry(format!("{region}.price_index"))
            .or_insert_with(|| TargetSeries {
                normalization: Normalization::Level,
                weight: 1.0,
                points: BTreeMap::new(),
            })
            .points
            .insert(period, value);
    }
    Ok((set, report))
}
