import { describe, expect, it } from 'vitest';
import {
  type DocumentTask,
  documentTaskProblems,
  loadDocumentTasks,
} from '../src/catalog/document-tasks.js';
import { loadCatalog } from '../src/catalog/load.js';
import { fromRoot } from '../src/catalog/paths.js';
import { loadDocuments } from '../src/purejsimage/documents.js';

const [tasks, { cases: catalogCases }, documents] = await Promise.all([
  loadDocumentTasks(fromRoot()),
  loadCatalog(),
  loadDocuments(fromRoot()),
]);
const scientific = tasks.scientificQuestions ?? [];
/** Change one task in a copy of the file and list the problems. */
const problemsAfter = (id: string, change: (task: DocumentTask) => void) => {
  const copy = structuredClone(tasks);
  const task = [...copy.documentQuestions, ...(copy.scientificQuestions ?? [])].find(
    (candidate) => candidate.id === id,
  );
  if (!task) throw new Error(`No question ${id}`);
  change(task);
  return documentTaskProblems(copy, catalogCases, documents);
};
const answer = <Type extends DocumentTask['answer']['type']>(task: DocumentTask, type: Type) => {
  if (task.answer.type !== type) throw new Error(`${task.id} has another type of answer`);
  return task.answer as Extract<DocumentTask['answer'], { type: Type }>;
};
const place = <Type extends 'page' | 'samples'>(task: DocumentTask, type: Type) => {
  const [first] = task.where;
  if (first?.type !== type) throw new Error(`${task.id} has another type of place`);
  return first as Extract<DocumentTask['where'][number], { type: Type }>;
};
const kinds = (questions: DocumentTask[]) => new Set(questions.map(({ kind }) => kind));

describe('document questions', () => {
  it('agrees with the catalog and with the records of the documents', () => {
    expect(documentTaskProblems(tasks, catalogCases, documents)).toEqual([]);
    expect(tasks.documentQuestions.length).toBeGreaterThanOrEqual(20);
  });

  it('keeps document questions and scientific questions in separate blocks', () => {
    const cases = (questions: DocumentTask[]) => questions.flatMap((task) => task.cases);
    expect(cases(tasks.documentQuestions).filter((id) => !id.startsWith('document/'))).toEqual([]);
    // A scientific question can also name the document that shows its file.
    const documentOnly = scientific.filter(
      (task) => !task.cases.some((id) => id.startsWith('scientific/')),
    );
    expect(documentOnly).toEqual([]);
    expect(cases(scientific).filter((id) => !/^(?:scientific|document)\//.test(id))).toEqual([]);
    expect(Object.keys(tasks.pages).sort()).toEqual(
      [...new Set(cases(tasks.documentQuestions))].sort(),
    );
  });

  it('covers the situations that are easy to get wrong', () => {
    expect([...kinds(tasks.documentQuestions)]).toEqual(
      expect.arrayContaining([
        'table-value',
        'similar-values',
        'picture-value',
        'picture-box',
        'hidden-picture',
        'scan',
        'turned-page',
        'crop-box',
        'edition-change',
        'similar-documents',
        'not-stated',
        'wrong-total',
      ]),
    );
    if (scientific.length > 0)
      expect([...kinds(scientific)]).toEqual(
        expect.arrayContaining(['calibrated-height', 'uncalibrated-axis', 'spectrum-position']),
      );
  });

  it('notices a changed page, box, quote or check', () => {
    const id = 'germanium-dioxide-price-2024';
    const sheet = 'document/pdf/usgs-mcs2025-germanium-v1-1';
    expect(problemsAfter(id, (task) => task.cases.push('document/pdf/unknown'))).toEqual([
      `${id}: document/pdf/unknown is not in the catalog`,
    ]);
    expect(problemsAfter(id, (task) => Object.assign(place(task, 'page'), { page: 3 }))).toEqual([
      `${id}: ${sheet} has no page 3`,
    ]);
    expect(
      problemsAfter(id, (task) => Object.assign(place(task, 'page'), { box: [600, 10, 620, 20] })),
    ).toEqual([`${id}: a box leaves page 1`]);
    expect(
      problemsAfter(id, (task) => Object.assign(place(task, 'page'), { box: [20, 10, 20, 20] })),
    ).toEqual([`${id}: a box is empty`]);
    expect(
      problemsAfter(id, (task) => Object.assign(task.evidence, { text: 'word '.repeat(16) })),
    ).toEqual([`${id}: the quote has more than 15 words`]);
    expect(
      problemsAfter(id, (task) => {
        task.checkedBy = task.checkedBy.filter(({ tool }) => tool !== 'read by eye');
      }),
    ).toEqual([`${id}: nobody looked at the answer`]);
  });

  it('notices a download label that does not fit the files', () => {
    const inGit = 'germanium-dioxide-price-2024';
    expect(
      problemsAfter(inGit, (task) => {
        task.needsDownload = true;
      }),
    ).toEqual([`${inGit}: all files are in Git, so remove needsDownload`]);
    // The case of the tubulin stack is external.
    expect(
      problemsAfter(inGit, (task) => task.cases.push('scientific/tiff/tubulin-zstack')),
    ).toEqual([`${inGit}: a file is not in Git, so it needs needsDownload`]);
  });

  it('notices a page size that is not in the record of the document', () => {
    const copy = structuredClone(tasks);
    const size = copy.pages['document/pdf/usgs-mcs2025-gallium']?.[1];
    if (size) size[0] = 700;
    expect(documentTaskProblems(copy, catalogCases, documents)).toEqual([
      'document/pdf/usgs-mcs2025-gallium: the page sizes differ from its record',
    ]);
  });

  it('notices a number that does not fit the printed one', () => {
    const wrong = 'the value does not match the printed number';
    for (const [id, value] of [
      ['gallium-metal-imports-2024', 12000],
      ['ray-tracing-float32-error', 3.4e9],
      ['annealed-film-carrier-concentration', 8.9e-21],
      ['as-deposited-figure-of-merit', 11.37],
    ] as const)
      expect(
        problemsAfter(id, (task) => Object.assign(answer(task, 'printed'), { value })),
      ).toEqual([`${id}: ${wrong}`]);
    const merit = 'as-deposited-figure-of-merit';
    expect(
      problemsAfter(merit, (task) => {
        delete answer(task, 'printed').printedFactor;
      }),
    ).toEqual([`${merit}: ${wrong}`]);
    expect(
      problemsAfter(merit, (task) => Object.assign(answer(task, 'printed'), { decimals: 1 })),
    ).toEqual([`${merit}: the decimal digits do not match the printed number`]);
  });

  it('notices a picture answer that is not in the record of the document', () => {
    const id = 'microglia-picture-drawn-twice';
    expect(
      problemsAfter(id, (task) => Object.assign(answer(task, 'picture'), { places: 2 })),
    ).toEqual([`${id}: the record has 1 visible places, not 2`]);
    const map = 'fact-sheet-map-box';
    expect(
      problemsAfter(map, (task) => Object.assign(answer(task, 'picture'), { pixels: [500, 400] })),
    ).toEqual([`${map}: page 1 shows no picture of 500 by 400 pixels`]);
    expect(
      problemsAfter(map, (task) =>
        Object.assign(place(task, 'page'), { box: [108.5, 358.7, 565.5, 719.3] }),
      ),
    ).toEqual([`${map}: the box is not where the record has the picture`]);
  });

  it.skipIf(scientific.length === 0)('notices a wrong file, dataset or sample box', () => {
    const id = 'tubulin-brightest-plane';
    const changed = (change: object) =>
      problemsAfter(id, (task) => Object.assign(place(task, 'samples'), change));
    expect(changed({ file: 'small.tif' })).toEqual([
      `${id}: small.tif is not a file of scientific/tiff/tubulin-zstack`,
    ]);
    expect(changed({ dataset: 'stack' })).toEqual([
      `${id}: scientific/tiff/tubulin-zstack has no dataset stack`,
    ]);
    const original = 'lavender-panel-original';
    expect(
      problemsAfter(original, (task) => {
        task.cases = task.cases.filter((name) => name !== 'scientific/tiff/lavender-petal-3');
      }),
    ).toEqual([`${original}: scientific/tiff/lavender-petal-3 is not one of its cases`]);
    expect(changed({ plane: 26 })).toEqual([`${id}: series-0 has no plane 26`]);
    expect(changed({ box: [0, 0, 256, 257] })).toEqual([
      `${id}: a box leaves the samples of series-0`,
    ]);
    expect(changed({ box: [0, 0, 255.5, 256] })).toEqual([
      `${id}: a sample box needs whole numbers`,
    ]);
  });
});
