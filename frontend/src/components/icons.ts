export const icons = {
  overview: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  equity: 'M3 4v16h18M6 15l5-6 4 4 6-8',
  bond: 'M5 3h10l4 4v14H5ZM14 3v5h5M8 9h3m-3 4h8m-8 4h3M16 17a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z',
  gold: 'M6 10l2-6h10l2 6ZM8 7h10M3 20l2-6h10l2 6ZM5 17h10',
  cash: 'M4 6h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Zm10 6a2 2 0 1 1-4 0 2 2 0 0 1 4 0ZM6 12h1m10 0h1',
  strategy: 'M4 7h5m4 0h7M4 17h9m4 0h3M9 4v6m4 4v6',
  history: 'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l4 2',
  monitor: 'M3 12h4l3-6 4 12 3-6h4',
  accounts: 'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 20v-1a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v1',
  refresh: 'M20 11a8 8 0 1 0-2 6m2-11v5h-5',
  logout: 'M10 4H5v16h5m-1-8h12m-4-4 4 4-4 4',
  more: 'M5 12h.5m6.25 0h.5m6.25 0h.5',
  sun: 'M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
  moon: 'M21 14A9 9 0 0 1 10 3a8 8 0 0 0 11 11Z',
  scale: 'M12 3v17m-5 0h10M3 7l18-2M6 7l-4 8h8ZM18 6l-4 8h8Z',
  vault: 'M4 4h16v16H4ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM4 9h2m-2 6h2m11-5v4',
  liability: 'M5 3h14v18l-3-2-4 2-4-2-3 2ZM9 9h6m-6 4h4',
  shield: 'M12 3l8 3v5q0 6-8 10-8-4-8-10V6ZM9 12l2 2 4-5',
  calendar: 'M4 5h16v16H4ZM8 3v4m8-4v4M4 10h16m-12 5h4',
} as const

export type IconName = keyof typeof icons
