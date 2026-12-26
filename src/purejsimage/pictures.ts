import { createHash } from 'node:crypto';
import { readdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { createSchemaValidators, describeSchemaErrors } from '../validation/schema.js';
import { arrayValue, numberValue, record, stringValue } from './guards.js';

export interface PictureTolerance {
  mean: number;
  cell: number;
  sample: number;
}

export interface PictureFrame {
  frame: number;
  channels: 1 | 3 | 4;
  mean: number[];
  grid: [number, number];
  cells: number[][];
  samples: { x: number; y: number; value: number[] }[];
  sha256?: string;
}

export interface PictureRendering {
  color: 'stored' | 'srgb';
  converter?: string;
  tolerance: PictureTolerance;
  frames: PictureFrame[];
}

/** One file of expectations/pictures. Values are in levels: a full integer range is 255 levels. */
export interface PictureRecord {
  schemaVersion: 1;
  caseId: string;
  input: { path: string; bytes: number; sha256: string };
  reader: { name: string; version: string };
  stored: {
    width: number;
    height: number;
    orientation: number;
    bitDepth: number;
    channels: number;
    sampleType: 'unsigned' | 'float';
  };
  display: { width: number; height: number };
  frames: number;
  frameDurationsMs?: number[];
  renderings: PictureRendering[];
  checks: {
    name: string;
    version: string;
    result: 'agrees' | 'differs' | 'different size' | 'could not read';
    reason?: string;
    meanDifference?: number[];
    largestCellDifference?: number;
    frames?: number;
  }[];
  notes?: string[];
}

export interface PictureSamples {
  width: number;
  height: number;
  /** Samples of one pixel, in the order gray, gray and alpha, RGB or RGBA. */
  channels: 1 | 2 | 3 | 4;
  data: Uint8Array | Uint16Array | Float32Array;
  /** Samples from one row to the next. */
  stride: number;
  /** What to multiply each channel by to get levels. */
  scale: number[];
  premultiplied: boolean;
}

export interface PictureDifference {
  color: 'stored' | 'srgb';
  frame: number;
  /** PureJsImage minus the reference, for each channel. */
  mean: number[];
  largestCell: { channel: number; column: number; row: number; difference: number };
  largestSample: { channel: number; x: number; y: number; difference: number };
  /** True or false when the reference has a hash of every sample. */
  everySampleEqual?: boolean;
  withinTolerance: boolean;
}

/** Read and validate every file of expectations/pictures. */
export async function loadPictures(root: string): Promise<PictureRecord[]> {
  const folder = join(root, 'expectations', 'pictures');
  const { picture } = await createSchemaValidators(root);
  const names = (await readdir(folder)).filter((name) => name.endsWith('.json')).sort();
  return Promise.all(
    names.map(async (name) => {
      const value: unknown = JSON.parse(await readFile(join(folder, name), 'utf8'));
      if (!picture(value)) throw new Error(`${name}: ${describeSchemaErrors(picture.errors)}`);
      return value as PictureRecord;
    }),
  );
}

const spread = (values: readonly number[], full: number): number[] => {
  const first = values[0] ?? 0;
  if (values.length === 1) return [first, first, first, full];
  if (values.length === 3) return [...values, full];
  return [...values];
};

/** Read the samples of a PureJsImage raw picture, checking its shape. */
export function pictureSamples(value: unknown): PictureSamples {
  const raw = record(value, 'raw picture');
  const format = stringValue(raw.format, 'pixel format');
  const match = /^(gray|graya|rgb|rgba)(8|16|f32)$/.exec(format);
  if (!match) throw new Error(`Unexpected pixel format ${format}`);
  const channels = ({ gray: 1, graya: 2, rgb: 3, rgba: 4 } as const)[
    match[1] as 'gray' | 'graya' | 'rgb' | 'rgba'
  ];
  const width = numberValue(raw.width, 'width');
  const height = numberValue(raw.height, 'height');
  const { data: view } = raw;
  if (!ArrayBuffer.isView(view)) throw new Error('Raw picture has no samples');
  const bytes = match[2] === '8' ? 1 : match[2] === '16' ? 2 : 4;
  const stride = numberValue(raw.stride, 'stride') / bytes;
  const count = view.byteLength / bytes;
  if (!Number.isInteger(stride) || stride < width * channels || count < stride * height)
    throw new Error('Raw picture is shorter than its size');
  const data =
    bytes === 1
      ? new Uint8Array(view.buffer, view.byteOffset, count)
      : bytes === 2
        ? new Uint16Array(view.buffer, view.byteOffset, count)
        : new Float32Array(view.buffer, view.byteOffset, count);
  const depths =
    raw.sampleBitDepths === undefined
      ? []
      : arrayValue(raw.sampleBitDepths, 'sample depths').map((depth) =>
          numberValue(depth, 'sample depth'),
        );
  const scale = Array.from({ length: channels }, (_, channel) =>
    bytes === 4 ? 1 : 255 / (2 ** (bytes === 1 ? 8 : (depths[channel] ?? 16)) - 1),
  );
  return {
    width,
    height,
    channels,
    data,
    stride,
    scale,
    premultiplied: raw.alpha === 'premultiplied',
  };
}

/** Compare one decoded frame with its reference. Color where alpha rounds to 0 does not count. */
export function comparePicture(
  picture: PictureSamples,
  frame: PictureFrame,
  color: PictureRendering['color'],
  tolerance: PictureTolerance,
): PictureDifference {
  const { width, height, channels, data, stride, scale, premultiplied } = picture;
  const [columns, rows] = frame.grid;
  const full = data instanceof Float32Array ? 1 : 255;
  const [red, green, blue] = channels >= 3 ? [0, 1, 2] : [0, 0, 0];
  const alphaAt = channels === 2 ? 1 : channels === 4 ? 3 : -1;
  const scaleAt = (channel: number) => scale[channel] ?? 1;
  const pixel = new Float64Array(4);
  const read = (x: number, y: number) => {
    const at = y * stride + x * channels;
    const alpha = alphaAt < 0 ? full : (data[at + alphaAt] ?? 0) * scaleAt(alphaAt);
    const visible = alpha * (255 / full) < 0.5 ? 0 : premultiplied ? full / alpha : 1;
    pixel[0] = (data[at + red] ?? 0) * scaleAt(red) * visible;
    pixel[1] = (data[at + green] ?? 0) * scaleAt(green) * visible;
    pixel[2] = (data[at + blue] ?? 0) * scaleAt(blue) * visible;
    pixel[3] = alpha;
  };
  const shown = Math.max(frame.channels, channels === 2 ? 4 : channels);
  const sums = new Float64Array(4);
  const cell = new Float64Array(4);
  let largestCell = { channel: 0, column: 0, row: 0, difference: 0 };
  const reference = Array.from({ length: columns * rows }, (_, index) =>
    spread(
      frame.cells.map((values) => values[index] ?? 0),
      full,
    ),
  );
  for (let row = 0; row < rows; row += 1) {
    const top = Math.floor((row * height) / rows);
    const bottom = Math.floor(((row + 1) * height) / rows);
    for (let column = 0; column < columns; column += 1) {
      const left = Math.floor((column * width) / columns);
      const right = Math.floor(((column + 1) * width) / columns);
      cell.fill(0);
      for (let y = top; y < bottom; y += 1) {
        for (let x = left; x < right; x += 1) {
          read(x, y);
          for (let channel = 0; channel < 4; channel += 1)
            cell[channel] = (cell[channel] ?? 0) + (pixel[channel] ?? 0);
        }
      }
      for (let channel = 0; channel < shown; channel += 1) {
        const total = cell[channel] ?? 0;
        sums[channel] = (sums[channel] ?? 0) + total;
        const difference =
          total / ((bottom - top) * (right - left)) -
          (reference[row * columns + column]?.[channel] ?? 0);
        if (Math.abs(difference) > Math.abs(largestCell.difference))
          largestCell = { channel, column, row, difference };
      }
    }
  }
  const expected = spread(frame.mean, full);
  const mean = Array.from(
    { length: shown },
    (_, channel) => (sums[channel] ?? 0) / (width * height) - (expected[channel] ?? 0),
  );
  let largestSample = { channel: 0, x: 0, y: 0, difference: 0 };
  for (const { x, y, value } of frame.samples) {
    read(x, y);
    const wanted = spread(value, full);
    for (let channel = 0; channel < shown; channel += 1) {
      const difference = (pixel[channel] ?? 0) - (wanted[channel] ?? 0);
      if (Math.abs(difference) > Math.abs(largestSample.difference))
        largestSample = { channel, x, y, difference };
    }
  }
  const hash = frame.sha256 === undefined ? undefined : canonicalHash(picture);
  const everySampleEqual = hash === undefined ? undefined : hash === frame.sha256;
  return {
    color,
    frame: frame.frame,
    mean,
    largestCell,
    largestSample,
    ...(everySampleEqual === undefined ? {} : { everySampleEqual }),
    withinTolerance:
      everySampleEqual !== false &&
      mean.every((difference) => Math.abs(difference) <= tolerance.mean) &&
      Math.abs(largestCell.difference) <= tolerance.cell &&
      Math.abs(largestSample.difference) <= tolerance.sample,
  };
}

/** RGBA, 16 bits little endian, with 8-bit samples multiplied by 257 and hidden color set to 0. */
export function canonicalHash(picture: PictureSamples): string | undefined {
  const { width, height, channels, data, stride, scale, premultiplied } = picture;
  if (data instanceof Float32Array || premultiplied) return undefined;
  const factor = data instanceof Uint8Array ? 257 : 1;
  if (factor === 1 && scale.some((value) => value !== 255 / 65535)) return undefined;
  const digest = createHash('sha256');
  const row = Buffer.alloc(width * 8);
  const alphaAt = channels === 2 ? 1 : channels === 4 ? 3 : -1;
  const step = channels >= 3 ? 1 : 0;
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const at = y * stride + x * channels;
      const alpha = alphaAt < 0 ? 65535 : (data[at + alphaAt] ?? 0) * factor;
      for (let channel = 0; channel < 3; channel += 1) {
        const value = alpha < 128.5 ? 0 : (data[at + channel * step] ?? 0) * factor;
        row.writeUInt16LE(value, x * 8 + channel * 2);
      }
      row.writeUInt16LE(alpha, x * 8 + 6);
    }
    digest.update(row);
  }
  return digest.digest('hex');
}
