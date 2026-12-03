// panel/src/markdown.ts
// Tiny markdown subset -> AST -> DOM built with createElement/textContent.
// Untrusted text never reaches innerHTML. Supported: fenced code, inline code,
// bold, http(s) links, "- " lists, "#" headings, paragraphs.

export type Inline =
  | { t: "text"; v: string }
  | { t: "code"; v: string }
  | { t: "strong"; v: string }
  | { t: "link"; v: string; href: string };

export type Block =
  | { t: "p"; inl: Inline[] }
  | { t: "h"; level: number; inl: Inline[] }
  | { t: "code"; v: string }
  | { t: "ul"; items: Inline[][] };

const INLINE_RE = /`([^`\n]+)`|\*\*([^*\n]+)\*\*|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g;

export function parseInline(text: string): Inline[] {
  const out: Inline[] = [];
  let last = 0;
  INLINE_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = INLINE_RE.exec(text)) !== null) {
    if (m.index > last) out.push({ t: "text", v: text.slice(last, m.index) });
    if (m[1] !== undefined) out.push({ t: "code", v: m[1] });
    else if (m[2] !== undefined) out.push({ t: "strong", v: m[2] });
    else out.push({ t: "link", v: m[3] ?? "", href: m[4] ?? "" });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push({ t: "text", v: text.slice(last) });
  return out;
}

export function parseMarkdown(src: string): Block[] {
  const blocks: Block[] = [];
  const lines = src.replace(/\r\n?/g, "\n").split("\n");
  let para: string[] = [];
  let list: Inline[][] | null = null;
  let code: string[] | null = null;

  const flushPara = (): void => {
    if (para.length) blocks.push({ t: "p", inl: parseInline(para.join("\n")) });
    para = [];
  };
  const flushList = (): void => {
    if (list) blocks.push({ t: "ul", items: list });
    list = null;
  };

  for (const line of lines) {
    if (code !== null) {
      if (line.trimEnd() === "```") {
        blocks.push({ t: "code", v: code.join("\n") });
        code = null;
      } else code.push(line);
      continue;
    }
    if (line.startsWith("```")) {
      flushPara();
      flushList();
      code = [];
      continue;
    }
    const bullet = /^\s*[-*] +(.*)$/.exec(line);
    if (bullet) {
      flushPara();
      (list ??= []).push(parseInline(bullet[1] ?? ""));
      continue;
    }
    flushList();
    const heading = /^(#{1,3}) +(.*)$/.exec(line);
    if (heading) {
      flushPara();
      blocks.push({ t: "h", level: (heading[1] ?? "#").length, inl: parseInline(heading[2] ?? "") });
    } else if (line.trim() === "") flushPara();
    else para.push(line);
  }
  // An unterminated fence (streaming) is rendered as code so far.
  if (code !== null) blocks.push({ t: "code", v: code.join("\n") });
  flushPara();
  flushList();
  return blocks;
}

function inlineNodes(items: Inline[]): Node[] {
  return items.map((it) => {
    switch (it.t) {
      case "text":
        return document.createTextNode(it.v);
      case "code": {
        const n = document.createElement("code");
        n.textContent = it.v;
        return n;
      }
      case "strong": {
        const n = document.createElement("strong");
        n.textContent = it.v;
        return n;
      }
      case "link": {
        const n = document.createElement("a");
        n.textContent = it.v;
        n.href = it.href;
        n.target = "_blank";
        n.rel = "noopener noreferrer";
        return n;
      }
    }
  });
}

/** Replaces the children of `target` with the rendered markdown. */
export function renderMarkdown(target: HTMLElement, src: string): void {
  const nodes: Node[] = [];
  for (const b of parseMarkdown(src)) {
    switch (b.t) {
      case "p": {
        const n = document.createElement("p");
        n.append(...inlineNodes(b.inl));
        nodes.push(n);
        break;
      }
      case "h": {
        const n = document.createElement("h" + (b.level + 2));
        n.append(...inlineNodes(b.inl));
        nodes.push(n);
        break;
      }
      case "code": {
        const pre = document.createElement("pre");
        const c = document.createElement("code");
        c.textContent = b.v;
        pre.append(c);
        nodes.push(pre);
        break;
      }
      case "ul": {
        const ul = document.createElement("ul");
        for (const item of b.items) {
          const li = document.createElement("li");
          li.append(...inlineNodes(item));
          ul.append(li);
        }
        nodes.push(ul);
        break;
      }
    }
  }
  target.replaceChildren(...nodes);
}
