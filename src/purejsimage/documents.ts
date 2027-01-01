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
    largestDifference: DocumentDifferences;
    disagreements: { page: number; item: string; mupdf: string; poppler: string }[];
  };
  tolerance: DocumentDifferences;
  pages: DocumentPage[];
  pictures: DocumentPicture[];
  lines: { page: number; text: string; box: DocumentBox }[];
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
