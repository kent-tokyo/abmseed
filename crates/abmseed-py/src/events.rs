use super::{m, value};
use pyo3::{exceptions::PyValueError, prelude::*};
use std::collections::HashMap;

/// Ordered events with queue-local cancellation IDs and string payloads.
#[pyclass(module = "abmseed")]
pub(super) struct EventQueue {
    queue: m::Schedule<(u64, String)>,
    tickets: HashMap<u64, m::Ticket>,
    next_id: u64,
}
#[pymethods]
impl EventQueue {
    #[new]
    fn new() -> Self {
        Self {
            queue: m::Schedule::default(),
            tickets: HashMap::new(),
            next_id: 0,
        }
    }
    fn schedule(&mut self, time: u64, priority: u16, payload: String) -> PyResult<u64> {
        let id = self.next_id;
        let next_id = id
            .checked_add(1)
            .ok_or_else(|| PyValueError::new_err("event ID overflow"))?;
        let ticket = value(self.queue.schedule(time, priority, (id, payload)))?;
        self.tickets.insert(id, ticket);
        self.next_id = next_id;
        Ok(id)
    }
    fn cancel(&mut self, id: u64) -> Option<String> {
        let ticket = self.tickets.remove(&id)?;
        self.queue.cancel(ticket).map(|(_, payload)| payload)
    }
    /// Return (time, priority, ID, payload) without removing the event.
    fn peek(&self) -> Option<(u64, u16, u64, String)> {
        self.queue
            .peek()
            .map(|(time, priority, (id, payload))| (time, priority, *id, payload.clone()))
    }
    /// Remove the next event and advance the queue time.
    fn pop(&mut self) -> Option<(u64, u16, u64, String)> {
        let priority = self.queue.peek()?.1;
        let (time, (id, payload)) = self.queue.pop()?;
        self.tickets.remove(&id);
        Some((time, priority, id, payload))
    }
    #[getter]
    fn now(&self) -> u64 {
        self.queue.now()
    }
    fn __len__(&self) -> usize {
        self.queue.len()
    }
}
