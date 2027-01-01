import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { Ajv2020 } from 'ajv/dist/2020.js';
import type { DocumentPicture, DocumentRecord } from '../purejsimage/documents.js';
import { describeSchemaErrors } from '../validation/schema.js';
import type { CorpusCase } from './types.js';

/** Left, top, right, bottom. */
export type Box = [number, number, number, number];

export type Answer =
  | {
      type: 'printed';
      value: number;
      unit: string;
      printed: string;
      decimals: number;
      /** A factor that the page prints somewhere else, for example in the title of an axis. */
      printedFactor?: number;
    }
  | { type: 'number'; value: number; unit: string; tolerance: number }
  | { type: 'picture'; pixels: [number, number]; places: number }
  | { type: 'text' | 'not-stated'; text: string };

/** A box in points on the displayed page, or a box of samples in a scientific file. */
export type Place =
  | { type: 'page'; case: string; page: number; box: Box; tolerance: number }
  | {
      type: 'samples';
      case: string;
      file: string;
      /** The name of the dataset in the regions of the case. */
      dataset: string;
      plane?: number;
      /** The edge of the picture where row 0 is. */
      rows: 'top' | 'bottom';
      box: Box;
      tolerance: number;
    };

export interface DocumentTask {
  id: string;
  kind: string;
  cases: string[];
  /** Present when a file of the cases is not in Git. */
  needsDownload?: true;
  question: string;
  answer: Answer;
  where: Place[];
  evidence: { type: 'quote' | 'picture'; text: string };
  alsoAccept: string[];
  notTheAnswer: { value: string; why: string }[];
  checkedBy: { tool: string; version?: string; did: string }[];
  notes?: string[];
}

export interface DocumentTasks {
  schemaVersion: 1;
  about: string;
  /** Displayed width and height in points of every page, for each document. */
  pages: Record<string, [number, number][]>;
  documentQuestions: DocumentTask[];
  /** This block may be missing. */
  scientificQuestions?: DocumentTask[];
}

/** Read expectations/documents/tasks.json and check it against its schema. */
export async function loadDocumentTasks(root: string): Promise<DocumentTasks> {
  const read = async (...path: string[]): Promise<unknown> =>
    JSON.parse(await readFile(join(root, ...path), 'utf8'));
  const [schema, value] = await Promise.all([
    read('schemas', 'document-tasks.schema.json'),
    read('expectations', 'documents', 'tasks.json'),
  ]);
  const ajv = new Ajv2020({ allErrors: true, strict: true, strictRequired: false });
  const validate = ajv.compile(schema as object);
  if (!validate(value)) throw new Error(`tasks.json: ${describeSchemaErrors(validate.errors)}`);
  return value as DocumentTasks;
}

const raised = '⁰¹²³⁴⁵⁶⁷⁸⁹';

/** Read 11,000 or 3.4 × 10⁻⁹. */
function readPrinted(text: string): { value: number; decimals: number } | undefined {
  const match = /^([-−+]?)([\d,]+(?:\.(\d+))?)(?: × 10(⁻?)([⁰¹²³⁴⁵⁶⁷⁸⁹]+))?$/.exec(text);
  if (!match) return undefined;
  const [, sign, digits = '', fraction = '', minus, power = '⁰'] = match;
  const exponent = [...power].map((digit) => raised.indexOf(digit)).join('');
  const value = Number(`${digits.replaceAll(',', '')}e${minus ? '-' : ''}${exponent}`);
  return { value: sign && sign !== '+' ? -value : value, decimals: fraction.length };
}

/** Compare a picture answer with the record of its document. */
function pictureProblem(
  { pixels, places }: Extract<Answer, { type: 'picture' }>,
  { box, page, tolerance }: Extract<Place, { type: 'page' }>,
  pictures: DocumentPicture[],
): string | undefined {
  const shown = pictures
    .filter(({ width, height }) => width === pixels[0] && height === pixels[1])
    .flatMap(({ placements }) => placements)
    .filter((placed) => placed.page === page && placed.visible !== null);
  if (shown.length === 0) return `page ${page} shows no picture of ${pixels.join(' by ')} pixels`;
  const different = new Set(shown.map((placed) => placed.box.join())).size;
  if (different !== places) return `the record has ${different} visible places, not ${places}`;
  if (!shown.some((placed) => placed.box.every((v, i) => Math.abs(v - (box[i] ?? 0)) <= tolerance)))
    return 'the box is not where the record has the picture';
  return undefined;
}

/** Compare a sample box with the dataset that the regions of the case declare. */
function sampleProblem(
  place: Extract<Place, { type: 'samples' }>,
  entry: CorpusCase,
): string | undefined {
  if (!entry.assets.some(({ path }) => path === place.file))
    return `${place.file} is not a file of ${entry.id}`;
  const { comparison } = entry.expected;
  const regions = comparison.method === 'regions' ? comparison.regions : [];
  if (regions.length === 0) return undefined;
  const region = regions.find(({ dataset }) => dataset === place.dataset);
  if (!region) return `${entry.id} has no dataset ${place.dataset}`;
  const length = (id: string | undefined) => region.axes?.find((axis) => axis.id === id)?.length;
  const { displayAxes, fixedIndices } = region.selection;
  const fits = (last: number, limit: number | undefined) => limit === undefined || last <= limit;
  if (!fits(place.box[2], length(displayAxes[0])) || !fits(place.box[3], length(displayAxes[1])))
    return `a box leaves the samples of ${place.dataset}`;
  if (place.plane !== undefined && !fits(place.plane + 1, length(fixedIndices[0]?.axisId)))
    return `${place.dataset} has no plane ${place.plane}`;
  return undefined;
}

/**
 * List what the schema cannot check: cases, files, downloads, page sizes, boxes, pictures, printed
 * numbers, short quotes and the two checks.
 */
export function documentTaskProblems(
  tasks: DocumentTasks,
  cases: CorpusCase[],
  documents: DocumentRecord[],
): string[] {
  const problems: string[] = [];
  for (const [id, sizes] of Object.entries(tasks.pages)) {
    const pages = documents.find(({ caseId }) => caseId === id)?.pages;
    if (!pages) problems.push(`${id}: no record of this document`);
    else if (sizes.join(' ') !== pages.map(({ width, height }) => [width, height]).join(' '))
      problems.push(`${id}: the page sizes differ from its record`);
  }
  const ids = new Set<string>();
  for (const task of [...tasks.documentQuestions, ...(tasks.scientificQuestions ?? [])]) {
    const { answer } = task;
    const report = (problem: string | undefined) => {
      if (problem) problems.push(`${task.id}: ${problem}`);
    };
    if (ids.has(task.id)) report('the ID is used twice');
    ids.add(task.id);
    for (const id of task.cases)
      if (!cases.some((entry) => entry.id === id)) report(`${id} is not in the catalog`);
    const outside = cases.some(
      ({ id, assets }) =>
        task.cases.includes(id) && assets.some(({ storage }) => storage === 'external'),
    );
    if (outside && !task.needsDownload) report('a file is not in Git, so it needs needsDownload');
    if (!outside && task.needsDownload) report('all files are in Git, so remove needsDownload');
    for (const place of task.where) {
      const [left, top, right, bottom] = place.box;
      if (!task.cases.includes(place.case)) report(`${place.case} is not one of its cases`);
      if (left >= right || top >= bottom) report('a box is empty');
      if (place.type === 'samples') {
        if (!place.box.every(Number.isInteger)) report('a sample box needs whole numbers');
        const entry = cases.find(({ id }) => id === place.case);
        if (entry) report(sampleProblem(place, entry));
        continue;
      }
      const size = tasks.pages[place.case]?.[place.page - 1];
      if (!size) report(`${place.case} has no page ${place.page}`);
      else if (right > size[0] || bottom > size[1]) report(`a box leaves page ${place.page}`);
      const record = documents.find(({ caseId }) => caseId === place.case);
      if (answer.type === 'picture' && record)
        report(pictureProblem(answer, place, record.pictures));
    }
    if (task.evidence.type === 'quote' && task.evidence.text.split(/\s+/).length > 15)
      report('the quote has more than 15 words');
    if (!task.checkedBy.some(({ version }) => version !== undefined))
      report('no tool with a version checked the answer');
    if (!task.checkedBy.some(({ tool }) => tool === 'read by eye'))
      report('nobody looked at the answer');
    if (answer.type === 'printed') {
      const printed = readPrinted(answer.printed);
      const value = (printed?.value ?? Number.NaN) * (answer.printedFactor ?? 1);
      if (!(Math.abs(value - answer.value) <= Math.abs(value) * 1e-9))
        report('the value does not match the printed number');
      if (printed?.decimals !== answer.decimals)
        report('the decimal digits do not match the printed number');
    }
  }
  return problems;
}
