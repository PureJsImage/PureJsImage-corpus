import { readdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { createSchemaValidators, describeSchemaErrors } from '../validation/schema.js';

/** Left, top, right and bottom in points on the displayed page, from its top left corner. */
export type DocumentBox = [number, number, number, number];

export interface DocumentPage {
  /** The first page is 1. */
  page: number;
  /** Size after the crop and the page rotation. */
  width: number;
  height: number;
  rotation: 0 | 90 | 180 | 270;
  mediaBox: DocumentBox;
  /** Both boxes as the file writes them, in its own coordinates. */
  stored: { mediaBox: DocumentBox; cropBox: DocumentBox };
  /** False for a page whose text exists only in a picture. */
  storedText: boolean;
}

export interface DocumentPicture {
  /** PDF object number. */
  object: number;
  width: number;
  height: number;
  bits: number;
  colorSpace: string;
  encoding: 'flate' | 'jpeg' | 'ccitt' | 'jbig2' | 'jpx';
  paletteColors?: number;
  softMask?: { object: number; width: number; height: number; bits: number };
  /** `visible` is left out when nothing is clipped, and null when nothing is left to see. */
  placements: { page: number; box: DocumentBox; visible?: DocumentBox | null }[];
}

/** A panel of a figure and the original picture that it shows. */
export interface DocumentPanel {
  letter: string;
  page: number;
  /** PDF object number of the stored picture that holds the panel. */
  object: number;
  /** Place in the stored picture, in its pixels. */
  pixels: DocumentBox;
  /** Place on the displayed page, in points. */
  box: DocumentBox;
  /** `pixels` is the part of the original that the panel shows. */
  source: { caseId: string; path: string; pixels: DocumentBox };
  /** Pixels of the stored picture for one pixel of the original, across and down. */
  scale: [number, number];
  match: {
    correlation: number;
    /** Correlation after the gray curve. */
    withCurve: number;
    /** Root mean square of what differs after the gray curve, in gray values from 0 to 255. */
    difference: number;
    /** The largest shift of one of nine parts, in pixels of the stored picture. */
    largestShift: number;
    /** The best correlation with another original. */
    otherOriginal: number;
  };
  /** Gray values of the original and the values that the paper shows for them. */
  grayCurve: [number, number][];
  /** Lengths in pixels of the original (`original`) and of the stored picture. */
  scaleBar: { micrometers: number; original: number; expected: number; drawn: number };
}

export interface DocumentDifferences {
  page: number;
  picture: number;
  /** Start and end of a line of text, in reading direction. */
  lineSide: number;
  /** Top and bottom of a line of text. */
  lineEdge: number;
}

/** One file of expectations/documents for one PDF. */
export interface DocumentRecord {
  schemaVersion: 1;
  caseId: string;
  input: { path: string; bytes: number; sha256: string };
  coordinates: {
    unit: 'pt';
    origin: 'top-left';
    y: 'down';
    page: 'displayed';
    order: ['left', 'top', 'right', 'bottom'];
  };
  reader: { name: string; version: string };
  check: {
    name: string;
    version: string;
    /** The largest one within the tolerance. Larger ones are in `disagreements`. */
    largestDifference: DocumentDifferences;
    disagreements: { page: number; item: string; mupdf: string; poppler: string }[];
  };
  tolerance: DocumentDifferences;
  pages: DocumentPage[];
  pictures: DocumentPicture[];
  lines: { page: number; text: string; box: DocumentBox }[];
  /** Left out when no original of a figure is in the catalog. */
  panels?: DocumentPanel[];
}

/** Read and validate the PDF records of expectations/documents. */
export async function loadDocuments(root: string): Promise<DocumentRecord[]> {
  const folder = join(root, 'expectations', 'documents');
  const { document } = await createSchemaValidators(root);
  const names = (await readdir(folder)).filter((name) => /^document-pdf-.*\.json$/.test(name));
  return Promise.all(
    names.sort().map(async (name) => {
      const value: unknown = JSON.parse(await readFile(join(folder, name), 'utf8'));
      if (!document(value)) throw new Error(`${name}: ${describeSchemaErrors(document.errors)}`);
      return value as DocumentRecord;
    }),
  );
}

/** Boxes have two decimals, so one unit of the last place can be lost. */
const inside = ([left, top, right, bottom]: DocumentBox, outer: DocumentBox) =>
  left < right &&
  top < bottom &&
  left >= outer[0] - 0.02 &&
  top >= outer[1] - 0.02 &&
  right <= outer[2] + 0.02 &&
  bottom <= outer[3] + 0.02;

const apart = (one: number[], other: number[]) =>
  Math.max(...one.map((value, index) => Math.abs(value - (other[index] ?? Number.NaN))));

/** Compare the three places of a panel: in the stored picture, on the page and in the original. */
function panelProblems({ panels = [], pictures }: DocumentRecord): string[] {
  const problems: string[] = [];
  for (const { box, letter, object, page, pixels, scale, source } of panels) {
    const picture = pictures.find((entry) => entry.object === object);
    const place = picture?.placements.find((placed) => placed.page === page)?.box;
    if (!picture || !place) {
      problems.push(`panel ${letter} is in picture ${object}, which is not on page ${page}`);
      continue;
    }
    const [left, top, right, bottom] = pixels;
    if (!inside(pixels, [0, 0, picture.width, picture.height]))
      problems.push(`panel ${letter} leaves picture ${object}`);
    const across = (place[2] - place[0]) / picture.width;
    const down = (place[3] - place[1]) / picture.height;
    const onPage = [
      place[0] + left * across,
      place[1] + top * down,
      place[0] + right * across,
      place[1] + bottom * down,
    ];
    if (!(apart(onPage, box) <= 0.02))
      problems.push(`the box of panel ${letter} does not fit its pixels`);
    const shown = [
      (right - left) / (source.pixels[2] - source.pixels[0]),
      (bottom - top) / (source.pixels[3] - source.pixels[1]),
    ];
    if (!(apart(shown, scale) <= 0.001))
      problems.push(`the scale of panel ${letter} does not fit its original`);
  }
  return problems;
}

/** List what the schema cannot check in a record. This does not open the PDF. */
export function documentProblems(document: DocumentRecord): string[] {
  const { check, lines, pages, pictures, tolerance } = document;
  const problems: string[] = [];
  const sheet = (number: number, what: string): DocumentBox | undefined => {
    const page = pages[number - 1];
    if (page) return [0, 0, page.width, page.height];
    problems.push(`${what} is on page ${number}, which does not exist`);
    return undefined;
  };
  for (const [index, { page }] of pages.entries())
    if (page !== index + 1) problems.push(`page ${page} is not in order`);
  for (const line of lines) {
    const what = `line '${line.text}'`;
    const page = sheet(line.page, what);
    if (page && !inside(line.box, page)) problems.push(`${what} leaves page ${line.page}`);
    if (line.text.split(/\s+/).length > 15) problems.push(`${what} has more than 15 words`);
  }
  for (const { object, placements } of pictures)
    for (const placed of placements) {
      const what = `picture ${object}`;
      const page = sheet(placed.page, what);
      if (page && !inside(placed.box, page)) problems.push(`${what} leaves page ${placed.page}`);
      if (placed.visible && !inside(placed.visible, placed.box))
        problems.push(`the visible part of ${what} is larger than its box`);
    }
  for (const key of ['page', 'picture', 'lineSide', 'lineEdge'] as const)
    if (check.largestDifference[key] > tolerance[key])
      problems.push(`the largest difference of ${key} is over the tolerance`);
  return [...problems, ...panelProblems(document)];
}
