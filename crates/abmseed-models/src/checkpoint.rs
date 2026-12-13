//! Checks shared by the built-in model checkpoint formats.

pub(crate) fn check_version(format_version: u32, engine_version: &str) -> Result<(), &'static str> {
    if format_version != 1 || engine_version != env!("CARGO_PKG_VERSION") {
        return Err("incompatible checkpoint version");
    }
    Ok(())
}

pub(crate) fn parse_u64(value: &str, error: &'static str) -> Result<u64, &'static str> {
    value.parse().map_err(|_| error)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn version_checks_format_and_engine() {
        assert_eq!(check_version(1, env!("CARGO_PKG_VERSION")), Ok(()));
        for (version, engine) in [
            (0, env!("CARGO_PKG_VERSION")),
            (2, env!("CARGO_PKG_VERSION")),
            (1, "other"),
        ] {
            assert_eq!(
                check_version(version, engine),
                Err("incompatible checkpoint version")
            );
        }
    }

    #[test]
    fn decimal_parsing_preserves_u64_parser_behavior_and_error() {
        for (text, expected) in [
            ("0", 0),
            ("01", 1),
            ("+1", 1),
            ("18446744073709551615", u64::MAX),
        ] {
            assert_eq!(parse_u64(text, "invalid checkpoint tick"), Ok(expected));
        }
        for text in ["", "-1", "1.0", " 1", "18446744073709551616"] {
            assert_eq!(
                parse_u64(text, "invalid checkpoint tick"),
                Err("invalid checkpoint tick")
            );
        }
        assert_eq!(
            parse_u64("bad", "invalid checkpoint seed"),
            Err("invalid checkpoint seed")
        );
        assert_eq!(
            parse_u64("bad", "invalid checkpoint minimum"),
            Err("invalid checkpoint minimum")
        );
    }
}
