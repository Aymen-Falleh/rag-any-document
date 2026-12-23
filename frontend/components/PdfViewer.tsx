"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import "react-pdf/dist/Page/TextLayer.css";
import { Icon } from "./Icons";

pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();

type Box = [number, number, number, number, number];
const ZOOMS = [1, 1.25, 1.5, 2];

/**
 * One PDF page on the desk. `boxes` are PDF points (PyMuPDF coordinates), one per cited line;
 * once the page has painted, the view scrolls to them and the ink sweeps line by line.
 * `inkKey` changes on every citation click, so clicking the same one again replays the sweep.
 */
export default function PdfViewer({ url, page, boxes, inkKey }: { url: string; page: number; boxes: Box[]; inkKey: number }) {
  const scroller = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const [numPages, setNumPages] = useState(0);
  const [current, setCurrent] = useState(page);
  const [painted, setPainted] = useState(0);
  const [jump, setJump] = useState(String(page));

  useEffect(() => setCurrent(page), [page, url, inkKey]);
  useEffect(() => setJump(String(current)), [current]);
  useEffect(() => setPainted(0), [url]);
  useLayoutEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const measure = () => setRoom(el.clientWidth);
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const gutter = room < 520 ? 12 : 36;
  const width = Math.floor(Math.max(220, Math.min(860, room - gutter * 2 - 1))) * zoom;
  const scale = size ? width / size.w : 1;
  const marks = boxes.filter((b) => b[0] === current);
  const ready = painted === current && !!size;

  // bring the cited lines into the upper third of the view
  useEffect(() => {
    const el = scroller.current;
    if (!ready || !el) return;
    const top = marks.length ? Math.min(...marks.map((b) => b[2])) * scale + 28 - el.clientHeight * 0.32 : 0;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollTo({ top: Math.max(0, top), behavior: calm ? "auto" : "smooth" });
    // zooming must not move the reader, so scale is left out on purpose
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, inkKey, current]);

  function go(n: number) {
    const next = Math.min(Math.max(1, n || current), numPages || n);
    setCurrent(next);
    setJump(String(next));
  }

  // each line starts as the previous one ends, faster on long passages
  const pace = Math.min(1, 6 / Math.max(1, marks.length));
  let delay = 450;

  const tool = "grid size-9 place-items-center rounded-lg text-desk-ink hover:bg-desk-line disabled:opacity-35 disabled:hover:bg-transparent";

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div ref={scroller} className="min-h-0 flex-1 overflow-auto [scrollbar-gutter:stable]">
        <div className="mx-auto w-fit py-7" style={{ paddingInline: gutter }}>
          <Document
            file={url}
            onLoadSuccess={(d) => setNumPages(d.numPages)}
            loading={<p className="reading py-24 text-sm text-desk-muted">Opening the document…</p>}
            error={<p className="py-24 text-sm text-desk-ink">This PDF could not be displayed. The quote and its location are still correct.</p>}
          >
            <div
              key={current}
              className="sheet sheet-in relative"
              style={{ width, minHeight: size ? size.h * scale : width * 1.4 }}
            >
              <Page
                pageNumber={current}
                width={width}
                renderAnnotationLayer={false}
                loading={null}
                onLoadSuccess={(p) => setSize({ w: p.originalWidth, h: p.originalHeight })}
                onRenderSuccess={() => setPainted(current)}
              />
              {ready &&
                marks.map((b, i) => {
                  const w = (b[3] - b[1]) * scale;
                  const d = Math.max(140, Math.min(560, w * 1.1)) * pace;
                  const style = {
                    left: b[1] * scale - 4,
                    top: b[2] * scale - 1,
                    width: w + 8,
                    height: (b[4] - b[2]) * scale + 2,
                    "--delay": `${delay}ms`,
                    "--d": `${d}ms`,
                  } as React.CSSProperties;
                  delay += d * 0.85;
                  return <div key={`${inkKey}-${i}`} className="ink" style={style} />;
                })}
            </div>
          </Document>
        </div>
      </div>
      <div className="flex items-center justify-between gap-3 border-t border-desk-line px-3 py-2 text-sm text-desk-ink">
        <div className="flex items-center gap-1">
          <button className={tool} disabled={current <= 1} onClick={() => go(current - 1)} aria-label="Previous page">
            <Icon name="left" />
          </button>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              go(Number(jump));
            }}
            className="flex items-center gap-2 tabular-nums"
          >
            <input
              aria-label="Go to page"
              inputMode="numeric"
              value={jump}
              onChange={(e) => setJump(e.target.value.replace(/\D/g, ""))}
              onBlur={() => go(Number(jump))}
              className="w-14 rounded-md border border-desk-line bg-desk-deep px-2 py-1 text-center"
            />
            <span className="text-desk-muted">of {numPages || "…"}</span>
          </form>
          <button
            className={tool}
            disabled={!!numPages && current >= numPages}
            onClick={() => go(current + 1)}
            aria-label="Next page"
          >
            <Icon name="right" />
          </button>
        </div>
        <div className="flex items-center gap-1">
          <button
            className={tool}
            disabled={zoom === ZOOMS[0]}
            onClick={() => setZoom(ZOOMS[ZOOMS.indexOf(zoom) - 1])}
            aria-label="Zoom out"
          >
            <Icon name="zoomOut" />
          </button>
          <span className="w-11 text-center tabular-nums text-desk-muted">{zoom * 100}%</span>
          <button
            className={tool}
            disabled={zoom === ZOOMS[ZOOMS.length - 1]}
            onClick={() => setZoom(ZOOMS[ZOOMS.indexOf(zoom) + 1])}
            aria-label="Zoom in"
          >
            <Icon name="zoomIn" />
          </button>
        </div>
      </div>
    </div>
  );
}
