// Initialize the abmseed Wasm module before constructing this model.
import { PeriodicGrid } from "../../target/web/abmseed.js";

// Synchronous binary opinions on a periodic grid.
export class MajorityGrid {
  constructor(width, height, opinions) {
    this.grid = new PeriodicGrid(width, height);
    if (opinions.length !== this.grid.area || opinions.some(value => value !== 0 && value !== 1)) {
      this.grid.free();
      throw new Error("opinions must contain one binary value per cell");
    }
    this.opinions = [...opinions];
  }
  step() {
    const previous = this.opinions;
    const updated = [...previous];
    for (let cell = 0; cell < this.grid.area; cell++) {
      const ones = [...this.grid.neighbors(cell)].reduce((total, neighbor) => total + previous[neighbor], 0);
      if (ones > 4) updated[cell] = 1;
      else if (ones < 4) updated[cell] = 0;
    }
    this.opinions = updated;
    return updated.reduce((total, value) => total + value, 0);
  }
  free() { this.grid.free(); }
}
