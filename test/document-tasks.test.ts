import { describe, expect, it } from 'vitest';
import {
  type DocumentTask,
  type DocumentTasks,
  documentTaskProblems,
  loadDocumentTasks,
} from '../src/catalog/document-tasks.js';
import { loadCatalog } from '../src/catalog/load.js';
import { fromRoot } from '../src/catalog/paths.js';

const tasks = await loadDocumentTasks(fromRoot());
const scientific = tasks.scientificQuestions ?? [];
const kinds = (questions: DocumentTask[]) => new Set(questions.map(({ kind }) => kind));

describe('document questions', () => {
  it('has pages, boxes, quotes and checks that fit together', () => {
    expect(documentTaskProblems(tasks)).toEqual([]);
    expect(tasks.documentQuestions.length).toBeGreaterThanOrEqual(20);
    expect(tasks.documentQuestions.length + scientific.length).toBeLessThanOrEqual(30);
  });

  it('keeps document questions and scientific questions in separate blocks', () => {
    const cases = (questions: DocumentTask[]) => questions.flatMap((task) => task.cases);
    expect(cases(tasks.documentQuestions).filter((id) => !id.startsWith('document/'))).toEqual([]);
    expect(cases(scientific).filter((id) => !id.startsWith('scientific/'))).toEqual([]);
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

  it('uses only cases of the catalog', async () => {
    const known = new Set((await loadCatalog()).cases.map(({ id }) => id));
    const used = [...tasks.documentQuestions, ...scientific].flatMap((task) => task.cases);
    expect([...new Set(used)].filter((id) => !known.has(id)).sort()).toEqual([]);
  });

  it('finds a wrong page, a box outside the page and a missing look at the file', () => {
    const [first] = tasks.documentQuestions;
    if (!first) throw new Error('No question');
    const [place] = first.where;
    if (place?.type !== 'page') throw new Error('No page');
    const check = (change: Partial<DocumentTask>) =>
      documentTaskProblems({
        ...tasks,
        documentQuestions: [{ ...first, ...change }],
        scientificQuestions: [],
      } satisfies DocumentTasks);
    expect(check({})).toEqual([]);
    expect(check({ where: [{ ...place, page: 3 }] })).toEqual([
      `${first.id}: ${place.case} has no page 3`,
    ]);
    expect(check({ where: [{ ...place, box: [600, 10, 620, 20] }] })).toEqual([
      `${first.id}: a box leaves page 2`,
    ]);
    expect(check({ where: [{ ...place, box: [20, 10, 20, 20] }] })).toEqual([
      `${first.id}: a box is empty`,
    ]);
    expect(
      check({ checkedBy: first.checkedBy.filter(({ tool }) => tool !== 'read by eye') }),
    ).toEqual([`${first.id}: nobody looked at the answer`]);
    expect(
      check({
        answer: { type: 'printed', value: 1.5, unit: 'mm', printed: '1.50', decimals: 1 },
      }),
    ).toEqual([`${first.id}: the decimal digits do not match the printed value`]);
  });
});
