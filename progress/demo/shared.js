// What app.js and worker.js share: whole numbers first, then the picture (320 x 240, RGB565).
export const WAKE = 0, PUT = 1, GOT = 2, DRAWN = 3, DOWN = 4, RING = 8, KEYS = 1024, PICTURE = 4 * (RING + KEYS);
export const SIZE = PICTURE + 320 * 240 * 2;
