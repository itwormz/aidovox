"use strict";
// Moving a row by its handle with a mouse or a finger. `spot(y)` tells where it would land:
// inside `box`, before `next` or, without one, before `end`. `drop` gets that place.
window.dragRow = (event, title, row, spot, drop) => {
  if (event.button) return;
  event.preventDefault();
  const part = (text, name) => { const node = document.createElement("div"); node.textContent = text; node.className = name; return node; };
  const line = part("", "drop-line"), ghost = part(title, "drag-ghost");
  let x = event.clientX, y = event.clientY, frame = 0, target = null;
  const follow = () => {
    const edge = 90, over = y < edge ? y - edge : Math.max(0, y - (window.innerHeight - edge));
    if (over) window.scrollBy(0, over / 5);
    line.remove(); // it must not be taken for the end
    target = spot(y); target.box.insertBefore(line, target.next || target.end || null);
    ghost.style.transform = `translate(${x + 14}px, ${y - 14}px)`;
    frame = requestAnimationFrame(follow);
  };
  const end = done => {
    cancelAnimationFrame(frame); line.remove(); ghost.remove(); row.classList.remove("dragging"); document.body.classList.remove("sorting");
    for (const [name, handler] of Object.entries(handlers)) document.removeEventListener(name, handler);
    if (done && target && target.next !== row) drop(target);
  };
  const handlers = { pointermove: e => { x = e.clientX; y = e.clientY; }, pointerup: () => end(true), pointercancel: () => end(false), keydown: e => { if (e.key === "Escape") end(false); } };
  for (const [name, handler] of Object.entries(handlers)) document.addEventListener(name, handler);
  row.classList.add("dragging"); document.body.classList.add("sorting"); ghost.popover = "manual"; document.body.append(ghost); ghost.showPopover();
  follow();
};
