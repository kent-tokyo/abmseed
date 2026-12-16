# Python experiment result tables

`abmseed.table.Table` provides a small, typed, immutable-copy table for experiment results. It ships inside the Python wheel and uses only the standard library unless a dataframe conversion is requested.

```python
from abmseed.table import Table

results = Table.from_records([
    {'scenario': 'baseline', 'seed': '1', 'score': 0.4},
    {'scenario': 'baseline', 'seed': '2', 'score': 0.6},
    {'scenario': 'treatment', 'seed': '1', 'score': 0.7},
])
print(results.group_mean(['scenario'], 'score').records())
frame = results.to_pandas()  # optional pandas installation
```

The public operations are:

1. `from_records` — construct from row dictionaries.
2. `from_columns` — construct from equally sized column lists.
3. `columns` — return ordered column names.
4. `schema` — return column types.
5. `row_count` — count rows.
6. `records` — return detached row dictionaries.
7. `column` — return a detached column list.
8. `select` — choose and reorder columns.
9. `drop` — remove columns.
10. `rename` — rename columns with collision checks.
11. `with_column` — append a typed column.
12. `filter_equal` — retain rows matching a scalar or null.
13. `filter_range` — retain rows in an inclusive numeric range.
14. `sort` — stable ordered sort with nulls last.
15. `slice` — select a half-open range of rows.
16. `head` — select initial rows.
17. `tail` — select final rows.
18. `distinct` — retain the first copy of each distinct row.
19. `concat` — concatenate identical ordered schemas.
20. `group_count` — count rows per key.
21. `group_mean` — mean of non-null numeric values per key.
22. `group_min` — minimum non-null typed value per key.
23. `group_max` — maximum non-null typed value per key.
24. `left_join` — many-to-one left join with unique right keys.
25. `to_json` — export a versioned schema and records.
26. `from_json` — validate and import that JSON representation.
27. `to_csv` — export a human-readable CSV.
28. `to_pandas` — convert to a pandas DataFrame.
29. `from_pandas` — convert a pandas DataFrame.
30. `to_polars` — convert to a Polars DataFrame.
31. `from_polars` — convert a Polars DataFrame.
32. `to_arrow` — convert to a PyArrow Table.
33. `from_arrow` — convert a PyArrow Table.

Columns have one of `null`, `bool`, `int`, `float`, or `str` plus optional `None` values. Integers are signed 64-bit; floats must be finite and have magnitude at most 1e100. Mixed non-null types within a column are rejected rather than coerced. Names start with an ASCII letter and contain ASCII letters, digits or underscores. A table has at most 64 columns, 10,000 rows, 200,000 cells and one million string characters in total; each string has at most 4,096 characters.

For an empty table, supply an ordered schema, such as `Table.from_records([], schema={'seed': 'str', 'score': 'float'})`. An explicit schema also preserves the intended type of a column containing only nulls. Table operations return new tables or detached copies. Sort is stable and places nulls last, including in descending order. Group output follows first occurrence of each key; null keys form a group. `group_count` counts rows, while the other grouped operations ignore null values and return null for a group with no non-null values. Means are returned as floats; a nonzero mean too small to represent is null. These are descriptive aggregates, not uncertainty estimates.

A left join requires matching key types and unique **non-null** right-side keys. Null keys never match. Left order is retained; rename overlapping non-key columns first. Group result names (`count`, `mean`, `min`, `max`) must not collide with key names. Filter bounds must have the same numeric type as the selected column.

JSON preserves schema, nulls and integer values when read by this module; ordinary JavaScript numbers and spreadsheet software cannot represent every 64-bit integer exactly. Keep u64 seeds, tick IDs and other identifiers as canonical decimal strings. CSV is a presentation format: it does not preserve column types, and null and empty string are not distinguishable. By default, `to_csv` prefixes a single quote to strings beginning with spreadsheet formula characters (`=`, `+`, `-`, `@`) after whitespace, or beginning with tab, carriage return or newline. This changes those strings and is not a guarantee for every spreadsheet application. Set `spreadsheet_safe=False` only when exact raw text is required and the consumer is trusted.

Pandas, Polars and PyArrow are optional and imported only when used; install the desired library separately. `to_pandas` uses object columns to preserve Python scalar types and nulls. Supply a schema when importing an empty pandas DataFrame or when preserving an all-null column's intended type. Pandas `NA`, `NaT` and float NaN are treated as null; unsupported values are rejected. An external DataFrame may already have rounded a large integer before import. Polars and Arrow conversions preserve supported explicit null, boolean, signed-64 integer, float64 and string schemas, including empty and all-null tables; cast unsupported types before importing. Conversions make copies and do not preserve external metadata, indexes or extension types.

JSON and CSV are not authenticated experiment records and do not establish source provenance. Preserve model versions, parameters, seed assignments and data provenance separately.
