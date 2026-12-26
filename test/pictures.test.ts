import { readFile } from 'node:fs/promises';
import { describe, expect, it } from 'vitest';
import { loadCatalog } from '../src/catalog/load.js';
import { fromRoot } from '../src/catalog/paths.js';
import {
  comparePicture,
  loadPictures,
  type PictureFrame,
  pictureSamples,
} from '../src/purejsimage/pictures.js';

const tolerance = { mean: 0.2, cell: 0.35, sample: 8 };
const flat = (values: number[]): PictureFrame => ({
  frame: 0,
  channels: values.length === 1 ? 1 : values.length === 3 ? 3 : 4,
  mean: values,
  grid: [2, 1],
  cells: values.map((value) => [value, value]),
  samples: [{ x: 1, y: 1, value: values }],
});
const raw = (format: string, data: Uint8Array | Uint16Array, channels: number, extra = {}) =>
  pictureSamples({
    width: 4,
    height: 2,
    format,
    stride: 4 * channels * data.BYTES_PER_ELEMENT,
    data: new Uint8Array(data.buffer),
    ...extra,
  });

describe('picture references', () => {
  it('has a valid record for the exact bytes of every ordinary picture', async () => {
    const [catalog, pictures] = await Promise.all([loadCatalog(), loadPictures(fromRoot())]);
    const ordinary = catalog.cases.filter((entry) => entry.domain === 'ordinary');
    expect(pictures.map((entry) => entry.caseId).sort()).toEqual(
      ordinary.map((entry) => entry.id).sort(),
    );
    for (const picture of pictures) {
      const entry = ordinary.find((candidate) => candidate.id === picture.caseId);
      const input = entry?.assets.find((asset) => asset.path === picture.input.path);
      expect(input?.sha256, picture.caseId).toBe(picture.input.sha256);
      expect(entry?.certification.status, picture.caseId).not.toBe('uncertified');
      for (const { frames } of picture.renderings)
        for (const { cells, channels, frame, grid, mean } of frames) {
          expect(frame).toBeLessThan(picture.frames);
          expect([mean.length, cells.length]).toEqual([channels, channels]);
          expect(cells.every((values) => values.length === grid[0] * grid[1])).toBe(true);
        }
    }
  });

  it('reports a picture that is half a level dark with its sign', () => {
    const half = Uint8Array.from({ length: 24 }, (_, index) => (index % 2 ? 100 : 99));
    const result = comparePicture(raw('rgb8', half, 3), flat([100, 100, 100]), 'stored', tolerance);
    expect(result.mean).toEqual([-0.5, -0.5, -0.5]);
    expect(result.withinTolerance).toBe(false);
    const same = comparePicture(
      raw('rgb8', new Uint8Array(24).fill(100), 3),
      flat([100, 100, 100]),
      'stored',
      tolerance,
    );
    expect(same.withinTolerance).toBe(true);
  });

  it('scales short samples, removes premultiplied alpha and ignores hidden color', () => {
    const deep = raw('gray16', new Uint16Array(8).fill(4095), 1, { sampleBitDepths: [12] });
    expect(comparePicture(deep, flat([255]), 'stored', tolerance).withinTolerance).toBe(true);
    const pixels = Uint8Array.from({ length: 32 }, (_, index) => (index % 4 === 3 ? 51 : 20));
    const straight = raw('rgba8', pixels, 4, { alpha: 'premultiplied' });
    expect(
      comparePicture(straight, flat([100, 100, 100, 51]), 'stored', tolerance).withinTolerance,
    ).toBe(true);
    const hidden = Uint8Array.from({ length: 32 }, (_, index) => (index % 4 === 3 ? 0 : 200));
    expect(
      comparePicture(raw('rgba8', hidden, 4), flat([0, 0, 0, 0]), 'stored', tolerance)
        .withinTolerance,
    ).toBe(true);
  });
});

interface NucleusSet {
  splits: Record<'tuning' | 'held-out', { name: string; imageSha256: string; nuclei: number }[]>;
}

describe('nucleus sets', () => {
  it.each([
    ['bbbc039', 10, 50],
    ['bbbc038', 10, 20],
  ])('keeps the tuning and held-out fields of %s apart', async (set, tuning, heldOut) => {
    const { splits } = JSON.parse(
      await readFile(fromRoot('expectations', 'nuclei', `${set}.json`), 'utf8'),
    ) as NucleusSet;
    const fields = [...splits.tuning, ...splits['held-out']];
    expect([splits.tuning.length, splits['held-out'].length]).toEqual([tuning, heldOut]);
    expect(new Set(fields.map((field) => field.name)).size).toBe(tuning + heldOut);
    expect(new Set(fields.map((field) => field.imageSha256)).size).toBe(tuning + heldOut);
    const { cases } = await loadCatalog();
    for (const split of ['tuning', 'held-out'] as const) {
      const entry = cases.find((candidate) => candidate.id === `scientific/${set}/${split}`);
      const paths = entry?.assets.map((asset) => asset.path.replace(/^.*\/|\.\w+$/g, ''));
      const names = splits[split].map((field) => field.name);
      expect(paths).toEqual([...names, ...names]);
    }
  });
});
