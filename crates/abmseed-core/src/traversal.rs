use std::collections::{BTreeSet, VecDeque};

pub(crate) fn shortest_path(
    adjacency: &[Option<BTreeSet<u32>>],
    start: u32,
    end: u32,
) -> Result<Option<Vec<u32>>, &'static str> {
    if adjacency
        .get(start as usize)
        .and_then(Option::as_ref)
        .is_none()
        || adjacency
            .get(end as usize)
            .and_then(Option::as_ref)
            .is_none()
    {
        return Err("invalid node ID");
    }
    let mut previous = vec![None; adjacency.len()];
    previous[start as usize] = Some(start);
    let mut queue = VecDeque::from([start]);
    while let Some(node) = queue.pop_front() {
        if node == end {
            let mut path = vec![end];
            let mut current = end;
            while current != start {
                current = previous[current as usize].unwrap();
                path.push(current);
            }
            path.reverse();
            return Ok(Some(path));
        }
        for &neighbor in adjacency[node as usize].as_ref().unwrap() {
            if previous[neighbor as usize].is_none() {
                previous[neighbor as usize] = Some(node);
                queue.push_back(neighbor);
            }
        }
    }
    Ok(None)
}

pub(crate) fn components(
    adjacency: &[Option<BTreeSet<u32>>],
    incoming: Option<&[Option<BTreeSet<u32>>]>,
) -> Vec<Vec<u32>> {
    let mut seen = vec![false; adjacency.len()];
    let mut components = Vec::new();
    for (index, neighbors) in adjacency.iter().enumerate() {
        if neighbors.is_none() || seen[index] {
            continue;
        }
        seen[index] = true;
        let mut queue = VecDeque::from([index as u32]);
        let mut component = Vec::new();
        while let Some(node) = queue.pop_front() {
            component.push(node);
            let outgoing = adjacency[node as usize].as_ref().unwrap().iter();
            let reverse = incoming
                .into_iter()
                .flat_map(|sets| sets[node as usize].as_ref().unwrap().iter());
            for &neighbor in outgoing.chain(reverse) {
                if !seen[neighbor as usize] {
                    seen[neighbor as usize] = true;
                    queue.push_back(neighbor);
                }
            }
        }
        component.sort_unstable();
        components.push(component);
    }
    components
}
