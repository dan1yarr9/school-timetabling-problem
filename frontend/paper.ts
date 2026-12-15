// Page links into the distributed paper. Page numbers come from
// /paper-index.json, which the build derives from the PDF itself.
type Entry = { id: string; page: number; title?: string; text?: string };
type PaperIndex = { version: string; sha256: string; page_count: number; sections: Entry[]; anchors: Entry[] };

let pending: Promise<PaperIndex | null> | undefined;

export function paperIndex() {
  pending ??= fetch('/paper-index.json')
    .then((response) => (response.ok ? (response.json() as Promise<PaperIndex>) : null))
    .catch(() => null);
  return pending;
}

/** A link to a paper section or anchor; the page is filled in by applyPaperLinks. */
export function paperLink(reference: string, label: string, className = '') {
  return `<a${className ? ` class="${className}"` : ''} href="/paper.pdf" data-paper-ref="${reference}" target="_blank" rel="noopener">${label}<span data-paper-page></span> ↗</a>`;
}

export async function applyPaperLinks(root: ParentNode = document) {
  const index = await paperIndex();
  if (!index) return;
  const entries = new Map([...index.sections, ...index.anchors].map((entry) => [entry.id, entry]));
  root.querySelectorAll<HTMLAnchorElement>('a[data-paper-ref]').forEach((link) => {
    const entry = entries.get(link.dataset.paperRef!);
    if (!entry) return;
    link.href = `/paper.pdf#page=${entry.page}`;
    const slot = link.querySelector('[data-paper-page]');
    if (slot) slot.textContent = ` · ${entry.page}-бет`;
  });
}
