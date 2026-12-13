// Exercise the replay controller with a minimal DOM, without launching a browser.
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const {source, data} = JSON.parse(fs.readFileSync(0, 'utf8'));
const elements = new Map();
let interval = null;
let keydown = null;
function element(id) {
  if (!elements.has(id)) {
    elements.set(id, {
      id, value: '', textContent: '', checked: id === 'highlight', disabled: false,
      clientLeft: 1, clientTop: 1, clientWidth: 100, clientHeight: 100,
      getContext: () => ({fillStyle: '', fillRect() {}}),
      getBoundingClientRect: () => ({left: 0, top: 0}),
      addEventListener(name, handler) { this[name] = handler; },
      click() { if (!this.disabled && this.onclick) this.onclick(); },
    });
  }
  return elements.get(id);
}
element('replay-data').textContent = JSON.stringify(data);
element('speed').value = '500';
const document = {
  getElementById: element,
  addEventListener(name, handler) { if (name === 'keydown') keydown = handler; },
};
vm.runInNewContext(source, {
  document, JSON, Number, String, Math,
  setInterval(handler) { interval = handler; return 1; },
  clearInterval() { interval = null; },
});
assert.match(element('time').textContent, /Step 0 of 4/);
element('next').click();
assert.match(element('time').textContent, /Step 1 of 4/);
element('end').click();
assert.match(element('time').textContent, /Step 4 of 4/);
element('start').click();
element('agent').value = '0';
element('agent').onchange();
assert.match(element('details').textContent, /Agent 0/);
element('clear-agent').click();
assert.equal(element('details').textContent, 'No agent selected.');
element('first-decision').click();
assert.match(element('details').textContent, /Agent /);
assert.match(element('time').textContent, new RegExp(`Step ${data.first_decision.frame} of 4`));
element('start').click();
element('play').click();
assert.equal(element('play').textContent, 'Pause');
interval();
assert.match(element('time').textContent, /Step 1 of 4/);
element('play').click();
assert.equal(element('play').textContent, 'Play');
keydown({target: {tagName: 'DIV'}, key: 'ArrowRight', preventDefault() {}});
assert.match(element('time').textContent, /Step 2 of 4/);
console.log('controller checks passed');
