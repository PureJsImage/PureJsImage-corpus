import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { Ajv2020 } from 'ajv/dist/2020.js';
import { describeSchemaErrors } from '../validation/schema.js';

/** Left, top, right, bottom. */
export type Box = [number, number, number, number];

export type Answer =
  | { type: 'printed'; value: number; unit: string; printed: string; decimals: number }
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

/** List what the schema cannot check: page numbers, boxes, short quotes and the two checks. */
export function documentTaskProblems(tasks: DocumentTasks): string[] {
  const problems: string[] = [];
  const ids = new Set<string>();
  for (const task of [...tasks.documentQuestions, ...(tasks.scientificQuestions ?? [])]) {
    const report = (problem: string) => problems.push(`${task.id}: ${problem}`);
    if (ids.has(task.id)) report('the ID is used twice');
    ids.add(task.id);
    for (const place of task.where) {
      const [left, top, right, bottom] = place.box;
      if (!task.cases.includes(place.case)) report(`${place.case} is not one of its cases`);
      if (left >= right || top >= bottom) report('a box is empty');
      if (place.type === 'samples') {
        if (!place.box.every(Number.isInteger)) report('a sample box needs whole numbers');
        continue;
      }
      const size = tasks.pages[place.case]?.[place.page - 1];
      if (!size) report(`${place.case} has no page ${place.page}`);
      else if (right > size[0] || bottom > size[1]) report(`a box leaves page ${place.page}`);
    }
    if (task.evidence.type === 'quote' && task.evidence.text.split(/\s+/).length > 15)
      report('the quote has more than 15 words');
    if (!task.checkedBy.some(({ version }) => version !== undefined))
      report('no tool with a version checked the answer');
    if (!task.checkedBy.some(({ tool }) => tool === 'read by eye'))
      report('nobody looked at the answer');
    if (task.answer.type === 'printed') {
      const digits = /^[\d,]+(?:\.(\d+))?/.exec(task.answer.printed.replace(/^[-−+]/, ''));
      if (!digits || (digits[1] ?? '').length !== task.answer.decimals)
        report('the decimal digits do not match the printed value');
    }
  }
  return problems;
}
