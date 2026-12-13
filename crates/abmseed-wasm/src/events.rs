use abmseed_models as m;
use std::collections::HashMap;
use wasm_bindgen::prelude::*;

/// Ordered string-payload events with queue-local cancellation IDs.
#[wasm_bindgen]
pub struct EventQueue {
    queue: m::Schedule<(u64, String)>,
    tickets: HashMap<u64, m::Ticket>,
    next_id: u64,
}
#[wasm_bindgen]
impl EventQueue {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Self {
        Self {
            queue: m::Schedule::default(),
            tickets: HashMap::new(),
            next_id: 0,
        }
    }
    pub fn schedule(&mut self, time: u64, priority: u16, payload: String) -> Result<u64, String> {
        let id = self.next_id;
        let next_id = id.checked_add(1).ok_or("event ID overflow")?;
        let ticket = self.queue.schedule(time, priority, (id, payload))?;
        self.tickets.insert(id, ticket);
        self.next_id = next_id;
        Ok(id)
    }
    pub fn cancel(&mut self, id: u64) -> Option<String> {
        let ticket = self.tickets.remove(&id)?;
        self.queue.cancel(ticket).map(|(_, payload)| payload)
    }
    /// Return a JSON event or undefined without removing it.
    pub fn peek(&self) -> Option<String> {
        self.queue.peek().map(|(time, priority, (id, payload))|
            serde_json::json!({"time": time.to_string(), "priority": priority, "id": id.to_string(), "payload": payload}).to_string())
    }
    /// Remove the next event and advance queue time.
    pub fn pop(&mut self) -> Option<String> {
        let priority = self.queue.peek()?.1;
        let (time, (id, payload)) = self.queue.pop()?;
        self.tickets.remove(&id);
        Some(serde_json::json!({"time": time.to_string(), "priority": priority, "id": id.to_string(), "payload": payload}).to_string())
    }
    #[wasm_bindgen(getter)]
    pub fn now(&self) -> u64 {
        self.queue.now()
    }
    #[wasm_bindgen(getter)]
    pub fn length(&self) -> usize {
        self.queue.len()
    }
}
impl Default for EventQueue {
    fn default() -> Self {
        Self::new()
    }
}
