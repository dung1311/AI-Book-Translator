/** Source PDF pane: one page rendered with pdf.js and the block regions drawn over it. */

import { ChevronLeft, ChevronRight, Minus, Plus, ScanLine } from "lucide-react";
import * as pdfjs from "pdfjs-dist/legacy/build/pdf.mjs";
import workerUrl from "pdfjs-dist/legacy/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";
import type { Block } from "../../api/client";
import { formatNumber } from "../../lib/format";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

const ZOOM_STEP = 0.1;
const ZOOM_MIN = 0.5;
const ZOOM_MAX = 2.5;
const PAGE_PADDING_PX = 48;
const MIN_WIDTH_CHANGE_PX = 4;

export function PdfPane({
  url,
  pageCount,
  page,
  onPage,
  blocks,
  hot,
  onHover,
  onPick,
}: {
  url: string;
  pageCount: number;
  page: number;
  onPage: (page: number) => void;
  blocks: Block[];
  hot: string | null;
  onHover: (blockId: string | null) => void;
  onPick: (blockId: string) => void;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [doc, setDoc] = useState<pdfjs.PDFDocumentProxy | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);
  const [width, setWidth] = useState(0);
  const [size, setSize] = useState<{ width: number; height: number; scale: number } | null>(null);
  const [showBoxes, setShowBoxes] = useState(false);

  useEffect(() => {
    const task = pdfjs.getDocument({ url });
    task.promise.then(setDoc, (reason: unknown) => setError(String(reason)));
    return () => {
      void task.destroy();
    };
  }, [url]);

  useEffect(() => {
    const element = scrollRef.current;
    if (!element) return;
    const observer = new ResizeObserver(() =>
      setWidth((current) =>
        Math.abs(element.clientWidth - current) < MIN_WIDTH_CHANGE_PX ? current : element.clientWidth,
      ),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!doc || width === 0 || !canvasRef.current) return;
    let cancelled = false;
    let renderTask: pdfjs.RenderTask | null = null;
    void doc.getPage(page).then((pdfPage) => {
      if (cancelled || !canvasRef.current) return;
      const base = pdfPage.getViewport({ scale: 1 });
      const scale = (Math.max(200, width - PAGE_PADDING_PX) / base.width) * zoom;
      const viewport = pdfPage.getViewport({ scale });
      const ratio = window.devicePixelRatio || 1;
      const offscreen = document.createElement("canvas");
      offscreen.width = Math.floor(viewport.width * ratio);
      offscreen.height = Math.floor(viewport.height * ratio);
      renderTask = pdfPage.render({
        canvas: offscreen,
        viewport,
        transform: ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0],
      });
      renderTask.promise.then(
        () => {
          const canvas = canvasRef.current;
          if (cancelled || !canvas) return;
          canvas.width = offscreen.width;
          canvas.height = offscreen.height;
          canvas.style.width = `${viewport.width}px`;
          canvas.style.height = `${viewport.height}px`;
          canvas.getContext("2d")?.drawImage(offscreen, 0, 0);
          setSize({ width: viewport.width, height: viewport.height, scale });
        },
        () => undefined,
      );
    });
    return () => {
      cancelled = true;
      renderTask?.cancel();
    };
  }, [doc, page, width, zoom]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: 0 });
  }, [page]);

  const regions = blocks.flatMap((block) =>
    block.boxes
      .filter((box) => box.page === page)
      .map((box, index) => ({ block, box, key: `${block.id}-${index}` })),
  );

  return (
    <section className="pane">
      <div className="pane-head">
        <span className="pane-label">Bản gốc · PDF</span>
        <div className="pane-tools">
          <button
            className="icon-btn"
            title={showBoxes ? "Ẩn khung trích xuất" : "Hiện khung trích xuất"}
            onClick={() => setShowBoxes(!showBoxes)}
            style={showBoxes ? { color: "var(--primary)" } : undefined}
          >
            <ScanLine size={17} />
          </button>
          <button className="icon-btn" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Trang trước">
            <ChevronLeft size={18} />
          </button>
          <span className="num">
            Trang {formatNumber(page)} / {formatNumber(pageCount)}
          </span>
          <button
            className="icon-btn"
            disabled={page >= pageCount}
            onClick={() => onPage(page + 1)}
            aria-label="Trang sau"
          >
            <ChevronRight size={18} />
          </button>
          <button
            className="icon-btn"
            disabled={zoom <= ZOOM_MIN}
            onClick={() => setZoom(Math.max(ZOOM_MIN, +(zoom - ZOOM_STEP).toFixed(2)))}
            aria-label="Thu nhỏ"
          >
            <Minus size={17} />
          </button>
          <span style={{ minWidth: 44, textAlign: "center" }}>{Math.round(zoom * 100)}%</span>
          <button
            className="icon-btn"
            disabled={zoom >= ZOOM_MAX}
            onClick={() => setZoom(Math.min(ZOOM_MAX, +(zoom + ZOOM_STEP).toFixed(2)))}
            aria-label="Phóng to"
          >
            <Plus size={17} />
          </button>
        </div>
      </div>
      <div className="pdf-scroll" ref={scrollRef}>
        {error && <div className="notice notice-danger">Không mở được PDF gốc: {error}</div>}
        <div className="pdf-page" style={size ? { width: size.width, height: size.height } : undefined}>
          <canvas ref={canvasRef} />
          {size &&
            regions.map(({ block, box, key }) => {
              const [x0, y0, x1, y1] = box.bbox;
              const flagged = block.status === "translated" && block.review.length > 0;
              const failed = block.status === "failed";
              return (
                <div key={key}>
                  {(flagged || failed) && (
                    <span
                      className={`pdf-dot ${failed ? "failed" : ""}`}
                      style={{ left: x0 * size.scale, top: y0 * size.scale }}
                    />
                  )}
                  <div
                    className={`pdf-box ${hot === block.id ? "hot" : ""} ${showBoxes ? "show" : ""}`}
                    style={{
                      left: x0 * size.scale - 3,
                      top: y0 * size.scale - 3,
                      width: (x1 - x0) * size.scale + 6,
                      height: (y1 - y0) * size.scale + 6,
                    }}
                    title={showBoxes ? `${block.type} · ${block.id}` : undefined}
                    onMouseEnter={() => onHover(block.id)}
                    onMouseLeave={() => onHover(null)}
                    onClick={() => onPick(block.id)}
                  />
                </div>
              );
            })}
        </div>
      </div>
    </section>
  );
}
