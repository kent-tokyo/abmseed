//! Shared node and edge checks for simple graphs.

pub(crate) fn next_id(len: usize) -> Result<u32, &'static str> {
    u32::try_from(len).map_err(|_| "too many nodes")
}

pub(crate) fn adjacency<T>(slots: &[Option<T>], node: u32) -> Option<&T> {
    slots.get(node as usize).and_then(Option::as_ref)
}

pub(crate) fn validate_edge<T>(slots: &[Option<T>], a: u32, b: u32) -> Result<(), &'static str> {
    if a == b {
        return Err("self edges are not supported");
    }
    if adjacency(slots, a).is_none() || adjacency(slots, b).is_none() {
        return Err("invalid node ID");
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn node_id_boundary() {
        assert_eq!(next_id(0), Ok(0));
        assert_eq!(next_id(u32::MAX as usize), Ok(u32::MAX));
        #[cfg(target_pointer_width = "64")]
        assert_eq!(next_id(u32::MAX as usize + 1), Err("too many nodes"));
    }
}
