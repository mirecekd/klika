// panel/src/dom.ts
// Tiny DOM helper. Text is always set through textContent, never innerHTML.

type Child = Node | string | null | undefined | false;

export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  props: Partial<{ class: string; text: string; type: string; id: string; title: string; placeholder: string; value: string }> = {},
  children: Child[] = [],
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (props.class) node.className = props.class;
  if (props.text !== undefined) node.textContent = props.text;
  for (const key of ["type", "id", "title", "placeholder", "value"] as const) {
    const v = props[key];
    if (v !== undefined) node.setAttribute(key, v);
  }
  for (const c of children) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c);
  }
  return node;
}

export function clear(node: Element): void {
  node.replaceChildren();
}
