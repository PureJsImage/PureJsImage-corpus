#!/usr/bin/env node
import { mkdir, writeFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';
import { loadCatalog } from '../catalog/load.js';
import { fromRoot } from '../catalog/paths.js';
import { materializeCase } from '../materialize/index.js';
import { callable, record } from './guards.js';
import { comparePicture, loadPictures, type PictureRecord, pictureSamples } from './pictures.js';
import { identifyPureJsImageLibrary } from './runner.js';

const { values } = parseArgs({
  options: {
    library: { type: 'string' },
    case: { type: 'string', multiple: true },
    output: { type: 'string' },
    'allow-differences': { type: 'boolean' },
  },
});
if (!values.library) throw new Error('Pass --library with a built PureJsImage checkout or package');

type Verdict = 'match' | 'different' | 'refused' | 'unavailable';
interface PictureResult {
  caseId: string;
  verdict: Verdict;
  color?: 'stored' | 'srgb';
  frames?: {
    frame: number;
    meanDifference: number[];
    largestCellDifference: number;
    largestSampleDifference: number;
    everySampleEqual?: boolean;
  }[];
  problems?: string[];
}

const limits = {
  maxPixels: 400_000_000,
  maxInputBytes: 400_000_000,
  maxDecodedBytes: 4_000_000_000,
  maxWidth: 100_000,
  maxHeight: 100_000,
};
const round = (value: number) => Number(value.toFixed(3)) + 0;

async function openLibrary(path: string) {
  const load = async (entry: string) =>
    record(await import(pathToFileURL(join(path, 'dist', entry)).href), entry);
  const [main, all, heic] = await Promise.all([
    load('index.js'),
    load('codec-entries/all.js'),
    load('codec-entries/experimental/heic.js'),
  ]);
  const { allCodecs } = all;
  if (!Array.isArray(allCodecs)) throw new Error('allCodecs is not an array');
  const images = record(
    callable(
      main.createImageLibrary,
      'createImageLibrary',
    )([...allCodecs, heic.experimentalHeifCodec]),
    'image library',
  );
  return async (file: string, frame: number | undefined) =>
    record(
      await callable(images.open, 'open').call(images, file, {
        limits,
        ...(frame === undefined ? {} : { frame }),
      }),
      'image',
    );
}

async function check(
  picture: PictureRecord,
  file: string,
  open: Awaited<ReturnType<typeof openLibrary>>,
): Promise<PictureResult> {
  const problems: string[] = [];
  // Formats with one picture refuse a frame number, and animations can require one.
  const first = await open(file, picture.frames > 1 ? 0 : undefined);
  const metadata = record(await callable(first.metadata, 'metadata').call(first), 'metadata');
  const { width, height, orientation } = picture.stored;
  const wanted = { width, height, orientation, frames: picture.frames };
  for (const [key, value] of Object.entries(wanted)) {
    const reported = metadata[key] ?? (key === 'width' || key === 'height' ? undefined : 1);
    if (reported !== value) problems.push(`${key} is ${String(reported)}, reference has ${value}`);
  }
  let best: PictureResult | undefined;
  let bestSize = Number.POSITIVE_INFINITY;
  const decoded = new Map<number, ReturnType<typeof pictureSamples>>();
  for (const rendering of picture.renderings) {
    const frames = [];
    for (const reference of rendering.frames) {
      let samples = decoded.get(reference.frame);
      if (!samples) {
        const image = reference.frame === 0 ? first : await open(file, reference.frame);
        const turned = record(callable(image.autoOrient, 'autoOrient').call(image), 'image');
        samples = pictureSamples(await callable(turned.toRaw, 'toRaw').call(turned));
        decoded.set(reference.frame, samples);
      }
      const { width: shownWidth, height: shownHeight } = picture.display;
      if (samples.width !== shownWidth || samples.height !== shownHeight)
        return {
          caseId: picture.caseId,
          verdict: 'different',
          problems: [
            ...problems,
            `decoded size is ${samples.width}x${samples.height}, reference is ${shownWidth}x${shownHeight}`,
          ],
        };
      frames.push(comparePicture(samples, reference, rendering.color, rendering.tolerance));
    }
    const good = frames.every((frame) => frame.withinTolerance);
    const size = Math.max(...frames.flatMap((frame) => frame.mean.map(Math.abs)));
    // A picture may keep its stored colors or be converted to sRGB. Report the closer one.
    if (!best || good || size < bestSize) {
      bestSize = good ? 0 : size;
      best = {
        caseId: picture.caseId,
        verdict: good && problems.length === 0 ? 'match' : 'different',
        color: rendering.color,
        frames: frames.map((frame) => ({
          frame: frame.frame,
          meanDifference: frame.mean.map(round),
          largestCellDifference: round(frame.largestCell.difference),
          largestSampleDifference: round(frame.largestSample.difference),
          ...(frame.everySampleEqual === undefined
            ? {}
            : { everySampleEqual: frame.everySampleEqual }),
        })),
        ...(problems.length > 0 ? { problems } : {}),
      };
      if (good) break;
    }
  }
  if (!best) throw new Error('Picture record has no renderings');
  return best;
}

const libraryPath = resolve(values.library);
const library = await identifyPureJsImageLibrary(libraryPath);
const open = await openLibrary(libraryPath);
const catalog = await loadCatalog();
const pictures = (await loadPictures(fromRoot())).filter(
  ({ caseId }) => !values.case || values.case.some((part) => caseId.includes(part)),
);
const results: PictureResult[] = [];
for (const picture of pictures) {
  const { caseId } = picture;
  const corpusCase = catalog.cases.find((candidate) => candidate.id === caseId);
  const input = corpusCase?.assets.find((asset) => asset.path === picture.input.path);
  let result: PictureResult = { caseId, verdict: 'unavailable' };
  let folder: string | undefined;
  try {
    if (!corpusCase || input?.sha256 !== picture.input.sha256)
      throw new Error('The catalog has other bytes for this picture');
    folder = await materializeCase(corpusCase, {
      root: fromRoot(),
      cacheRoot: fromRoot('.cache'),
      offline: true,
    });
    result = await check(picture, join(folder, picture.input.path), open);
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    const code = error instanceof Error && 'code' in error ? `${String(error.code)}: ` : '';
    result = {
      caseId,
      verdict: folder ? 'refused' : 'unavailable',
      problems: [`${code}${message}`],
    };
  }
  results.push(result);
  const parts = (result.frames ?? []).map(
    (frame) =>
      `frame ${frame.frame} mean [${frame.meanDifference.join(', ')}] cell ${frame.largestCellDifference} sample ${frame.largestSampleDifference}`,
  );
  process.stdout.write(
    `${result.verdict.padEnd(11)} ${caseId}${result.color === 'srgb' ? ' (sRGB)' : ''} ${[...parts, ...(result.problems ?? [])].join('; ')}\n`,
  );
}
const count = (verdict: Verdict) => results.filter((entry) => entry.verdict === verdict).length;
const summary = {
  match: count('match'),
  different: count('different'),
  refused: count('refused'),
  unavailable: count('unavailable'),
};
process.stdout.write(`${JSON.stringify(summary)}\n`);
if (values.output) {
  const target = resolve(values.output);
  await mkdir(dirname(target), { recursive: true });
  const report = {
    schemaVersion: 1,
    measuredAt: new Date().toISOString(),
    library,
    summary,
    results,
  };
  await writeFile(target, `${JSON.stringify(report, null, 2)}\n`);
}
if (summary.unavailable > 0 || (!values['allow-differences'] && summary.match < results.length))
  process.exitCode = 1;
