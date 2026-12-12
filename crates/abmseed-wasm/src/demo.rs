//! Browser-only demo. Rendering reads the same state as the library API.
use abmseed_models::{Model, Schelling};
use std::{cell::RefCell, rc::Rc};
use wasm_bindgen::{Clamped, prelude::*};
use web_sys::{CanvasRenderingContext2d, Document, HtmlCanvasElement, HtmlInputElement, ImageData};

const N: u32 = 96;
struct Demo {
    doc: Document,
    towns: [Schelling; 2],
    running: bool,
    contexts: [CanvasRenderingContext2d; 2],
}
fn towns(t: u8) -> [Schelling; 2] {
    [30, t].map(|threshold| Schelling::new(N, N, 80, threshold, 17).unwrap())
}
impl Demo {
    fn element(&self, id: &str) -> web_sys::Element {
        self.doc.get_element_by_id(id).unwrap()
    }
    fn draw(&self) {
        self.element("toggle")
            .set_text_content(Some(if self.running {
                "一時停止"
            } else {
                "再生"
            }));
        for (i, town) in self.towns.iter().enumerate() {
            let mut data = Vec::with_capacity((N * N * 4) as usize);
            let colors = [[244, 241, 231, 255], [12, 94, 97, 255], [239, 131, 74, 255]];
            for &c in town.snapshot() {
                data.extend_from_slice(&colors[c as usize]);
            }
            let bitmap = ImageData::new_with_u8_clamped_array_and_sh(Clamped(&data), N, N).unwrap();
            self.contexts[i].put_image_data(&bitmap, 0., 0.).unwrap();
            let stats = town.observe();
            self.element("clock")
                .set_text_content(Some(&format!("{:03}", stats.tick)));
            self.element(&format!("score{i}"))
                .set_text_content(Some(&format!(
                    "{:.1}%",
                    100. * stats.same_neighbor_share.unwrap_or_default()
                )));
            self.element(&format!("moves{i}"))
                .set_text_content(Some(&format!("移動 {} 人", stats.moves)));
        }
    }
    fn act(&mut self, action: &str) {
        match action {
            "toggle" => self.running = !self.running,
            "reset" | "threshold" => {
                self.running = false;
                let n = self
                    .element("threshold")
                    .unchecked_into::<HtmlInputElement>()
                    .value_as_number() as u8;
                self.element("value")
                    .set_text_content(Some(&format!("{n}%")));
                self.towns = towns(n);
            }
            "tick" if !self.running => return,
            _ => {
                if action == "step" {
                    self.running = false;
                }
                for town in &mut self.towns {
                    town.step();
                }
            }
        }
        self.draw();
    }
}
#[wasm_bindgen]
pub fn mount() {
    let win = web_sys::window().unwrap();
    let doc = win.document().unwrap();
    let contexts = ["board0", "board1"].map(|id| {
        doc.get_element_by_id(id)
            .unwrap()
            .unchecked_into::<HtmlCanvasElement>()
            .get_context("2d")
            .unwrap()
            .unwrap()
            .unchecked_into()
    });
    let demo = Rc::new(RefCell::new(Demo {
        doc,
        towns: towns(40),
        running: false,
        contexts,
    }));
    demo.borrow().draw();
    for action in ["threshold", "toggle", "step", "reset", "tick"] {
        let handle = Rc::clone(&demo);
        let callback = Closure::<dyn FnMut()>::new(move || handle.borrow_mut().act(action));
        let f = callback.as_ref().unchecked_ref();
        if action == "tick" {
            win.set_interval_with_callback_and_timeout_and_arguments_0(f, 120)
                .unwrap();
        } else {
            let event = if action == "threshold" {
                "input"
            } else {
                "click"
            };
            demo.borrow()
                .element(action)
                .add_event_listener_with_callback(event, f)
                .unwrap();
        }
        callback.forget();
    }
}
