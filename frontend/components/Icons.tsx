const paths = {
  plus: "M12 5v14M5 12h14",
  close: "M6 6l12 12M18 6L6 18",
  check: "M5 12.5l4.5 4.5L19 7.5",
  pencil: "M4 20l1-4L16 5l3 3L8 19l-4 1zM14 7l3 3",
  trash: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13M10 11v5M14 11v5",
  menu: "M4 7h16M4 12h16M4 17h16",
  panel: "M4 5h16v14H4zM9.5 5v14",
  left: "M14.5 6l-6 6 6 6",
  right: "M9.5 6l6 6-6 6",
  up: "M12 19V5M6 11l6-6 6 6",
  zoomIn: "M11 4a7 7 0 100 14 7 7 0 000-14zM16 16l4.5 4.5M11 8v6M8 11h6",
  zoomOut: "M11 4a7 7 0 100 14 7 7 0 000-14zM16 16l4.5 4.5M8 11h6",
  page: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
  out: "M10 4H5v16h5M9 12h11M16 8l4 4-4 4",
  retry: "M19 12a7 7 0 11-2.2-5.1M19 4v4h-4",
  missing: "M11 4a7 7 0 100 14 7 7 0 000-14zM16 16l4.5 4.5M8.8 8.8l4.4 4.4M13.2 8.8l-4.4 4.4",
};

export function Icon({ name, size = 18, className = "" }: { name: keyof typeof paths; size?: number; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
      className={`shrink-0 ${className}`}
    >
      <path d={paths[name]} />
    </svg>
  );
}
