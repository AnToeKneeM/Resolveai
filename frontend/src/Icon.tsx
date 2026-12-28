// Line icons on a 24 by 24 grid, drawn in the current text colour.
const PATHS = {
  chat: "M4 5h16v11H9l-5 4z M8 9h8 M8 12h5",
  ticket: "M3 7h18v3.5a1.5 1.5 0 0 0 0 3V17H3v-3.5a1.5 1.5 0 0 0 0-3z M14 7v2 M14 11v2 M14 15v2",
  approve: "M12 3l8 3v5c0 5-3.500 8.500-8 10-4.500-1.500-8-5-8-10V6z M8.500 12l2.500 2.500 4.500-5",
  audit: "M6 3h12v18H6z M9 8h6 M9 12h6 M9 16h4",
  lock: "M5 11h14v10H5z M8 11V7a4 4 0 0 1 8 0v4 M12 15v2.500",
  key: "M8 11a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M11 12l8-8 M16 7l3 3",
  laptop: "M5 5h14v10H5z M2 19h20",
  network: "M4 10a12 12 0 0 1 16 0 M7 13.500a7.500 7.500 0 0 1 10 0 M10 17a3 3 0 0 1 4 0 M12 20h.01",
  printer: "M7 9V3h10v6 M7 17H4V9h16v8h-3 M7 14h10v7H7z",
  warning: "M12 4l9 16H3z M12 10v4.500 M12 17.300h.01",
};

export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
