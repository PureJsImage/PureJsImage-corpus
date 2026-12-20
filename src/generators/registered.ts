import type { GeneratedFile } from './fixtures.js';

// A and B observe the same physical rectangle with different origins.
// C has equal dimensions but no correspondence. All integers are little-endian.
export function registeredFixture(variant: unknown): GeneratedFile[] {
  if (variant !== 'A' && variant !== 'B' && variant !== 'C')
    throw new Error('Expected control A, B or C');
  const shift = variant === 'B' ? 1 : 0;
  const offset = variant === 'C' ? 5 : shift;
  const header = [
    'Gwyddion Simple Field 1.0',
    'XRes = 10',
    'YRes = 8',
    // GSF offsets locate the field edges. Write the 1 µm sample pitch in metres.
    'XReal = 1e-5',
    'YReal = 8e-6',
    `XOffset = ${shift ? '1.5e-6' : '5e-7'}`,
    'YOffset = 5e-7',
    'XYUnits = m',
    '',
  ].join('\n');
  const start = header.length + 4 - (header.length % 4);
  const image = Buffer.alloc(start + 10 * 8 * 4);
  image.write(header, 'ascii');
  for (let j = 0; j < 8; j++) {
    for (let i = 0; i < 10; i++) {
      const x = i + shift;
      const y = j;
      const p = j * 10 + i;
      const value = x >= 2 && x <= 5 && y >= 2 && y <= 5 ? 200 + x + y : x + y * 7;
      image.writeFloatLE(variant === 'C' ? 80 - p : value, start + 4 * p);
    }
  }
  const counts = Buffer.alloc(1068 + 5 * 4 * 4);
  counts.write('MAPSPECTRA_DATA');
  counts.writeUint32LE(1001, 16);
  counts.writeUint32LE(20, 20);
  counts.writeUint32LE(5, 24);
  counts.writeUint32LE(4, 28);
  counts.writeUint32LE(2, 32);
  counts.writeUint32LE(2, 36);
  counts.writeUint32LE(1068, 40);
  counts.writeUint32LE(1, 44);
  counts.write('field.bmp', 48);
  let a = 0;
  let b = 0;
  for (let j = 0; j < 4; j++) {
    for (let i = 0; i < 5; i++) {
      const p = 5 * j + i;
      const first = 100 * j + 10 * i + 1 + offset;
      counts.writeUint16LE(first, 1068 + 4 * p);
      counts.writeUint16LE(1 + p, 1070 + 4 * p);
      a += first;
      b += p + 1;
    }
  }
  const spectrum = Buffer.alloc(3848);
  spectrum.writeFloatLE(0.7);
  spectrum.writeUint32LE(3840, 28);
  spectrum.writeUint16LE(2, 32);
  spectrum.writeUint32LE(500, 384);
  spectrum.writeFloatLE(1, 448);
  spectrum.writeFloatLE(1.5, 452);
  spectrum.writeUint32LE(a, 3840);
  spectrum.writeUint32LE(b, 3844);
  const ipr = Buffer.alloc(264);
  ipr.writeUint16LE(334);
  ipr.writeFloatLE(2, 64);
  ipr.writeFloatLE(2, 68);
  return [
    { path: 'map.spd', bytes: counts },
    { path: 'map.spc', bytes: spectrum },
    { path: 'field.ipr', bytes: ipr },
    { path: 'image.gsf', bytes: image },
  ];
}
