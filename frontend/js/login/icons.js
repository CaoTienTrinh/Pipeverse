// Một bộ icon nét 1.7px dùng chung; icon trang trí luôn đi kèm nhãn chữ.
const ns = "http://www.w3.org/2000/svg";
export function icon(name) {
  const svg = document.createElementNS(ns, "svg");
  svg.classList.add("icon");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", `#icon-${name}`);
  svg.append(use);
  return svg;
}
export function controlLabel(element, label, name, trailing = false) {
  const text = document.createElement("span");
  text.textContent = label;
  element.replaceChildren(
    ...(trailing ? [text, icon(name)] : [icon(name), text]),
  );
}
