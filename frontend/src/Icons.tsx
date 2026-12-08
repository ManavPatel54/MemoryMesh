const paths = {
  overview: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  source: 'M5 3h9l5 5v13H5z M14 3v6h5 M8 13h8 M8 17h6',
  layers: 'm12 3 10 5-10 5L2 8z M2 12l10 5 10-5 M2 16l10 5 10-5',
  check: 'M20 11v1a8 8 0 1 1-5-7 M9 10l3 3 8-8',
  plus: 'M12 5v14 M5 12h14',
  refresh: 'M20 10A8 8 0 1 0 20 16 M20 4v6h-6',
  search: 'M16.5 16.5l4 4 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0',
  close: 'm6 6 12 12 M18 6 6 18',
  storage: 'M3 7c0-5 18-5 18 0s-18 5-18 0z M3 7v10c0 5 18 5 18 0V7 M3 12c0 5 18 5 18 0',
  right: 'm9 6 6 6-6 6',
  network: 'm5 7 7-4 7 4v10l-7 4-7-4z M5 7l7 5 7-5 M12 12v9',
}
export function Icon({name, size = 18}: {name: keyof typeof paths, size?: number}) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]}/></svg>
}
