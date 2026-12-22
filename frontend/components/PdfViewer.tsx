"use client";

import { useEffect, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import "react-pdf/dist/Page/TextLayer.css";

pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();

type Box = [number, number, number, number, number];

/** Renders one PDF page and overlays highlight boxes given in PDF points (PyMuPDF coords). */
export default function PdfViewer({ url, page, boxes }: { url: string; page: number; boxes: Box[] }) {
  const wrap = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(480);
  const [pageSize, setPageSize] = useState<{ w: number; h: number } | null>(null);
  const [numPages, setNumPages] = useState(0);
  const [current, setCurrent] = useState(page);

  useEffect(() => {
    setCurrent(page);
  }, [page, url]);
  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(Math.max(240, el.clientWidth - 2)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const scale = pageSize ? width / pageSize.w : 1;
  const marks = boxes.filter((b) => b[0] === current);

  return (
    <div ref={wrap} className="space-y-2">
      <div className="flex items-center justify-between text-xs text-muted">
        <button disabled={current <= 1} onClick={() => setCurrent(current - 1)} className="px-2 disabled:opacity-30">
          ← Prev
        </button>
        <span>
          Page {current}
          {numPages ? ` of ${numPages}` : ""}
        </span>
        <button
          disabled={!!numPages && current >= numPages}
          onClick={() => setCurrent(current + 1)}
          className="px-2 disabled:opacity-30"
        >
          Next →
        </button>
      </div>
      <Document file={url} onLoadSuccess={(d) => setNumPages(d.numPages)} loading={<p className="text-sm text-muted">Loading PDF…</p>}>
        <div className="relative border border-line">
          <Page
            pageNumber={current}
            width={width}
            renderAnnotationLayer={false}
            onLoadSuccess={(p) => setPageSize({ w: p.originalWidth, h: p.originalHeight })}
          />
          {pageSize &&
            marks.map((b, i) => (
              <div
                key={i}
                className="pdf-mark pointer-events-none absolute"
                style={{
                  left: b[1] * scale - 2,
                  top: b[2] * scale - 1,
                  width: (b[3] - b[1]) * scale + 4,
                  height: (b[4] - b[2]) * scale + 2,
                }}
              />
            ))}
        </div>
      </Document>
    </div>
  );
}
