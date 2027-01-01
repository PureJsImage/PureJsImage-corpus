import { describe, expect, it } from 'vitest';
import { loadCatalog } from '../src/catalog/load.js';
import { fromRoot } from '../src/catalog/paths.js';
import {
  type DocumentRecord,
  documentProblems,
  loadDocuments,
} from '../src/purejsimage/documents.js';

const catalog = await loadCatalog();
const documents = await loadDocuments(fromRoot());
const find = (name: string) => {
  const found = documents.find((entry) => entry.caseId === `document/pdf/${name}`);
  if (!found) throw new Error(`No record for ${name}`);
  return found;
};
describe('document references', () => {
  it('has a valid record for the exact bytes of every PDF in Git', () => {
    const stored = catalog.cases.filter(
      (entry) => entry.format.family === 'pdf' && entry.assets[0]?.storage === 'vendored',
    );
    expect(documents.map((entry) => entry.caseId).sort()).toEqual(
      stored.map((entry) => entry.id).sort(),
    );
    for (const document of documents) {
      const entry = stored.find((candidate) => candidate.id === document.caseId);
      const input = entry?.assets.find((asset) => asset.path === document.input.path);
      expect(input, document.caseId).toMatchObject(document.input);
      expect(entry?.expected.metadata.pages, document.caseId).toBe(document.pages.length);
    }
  });

  it('keeps every box on its page and every difference within the tolerance', () => {
    for (const document of documents)
      expect(documentProblems(document), document.caseId).toEqual([]);
  });

  it('notices a picture or a line on the wrong page or outside of its page', () => {
    const problemsAfter = (change: (copy: DocumentRecord) => void) => {
      const copy = structuredClone(find('plos-0232992'));
      change(copy);
      return documentProblems(copy);
    };
    const figure = (copy: DocumentRecord) => {
      const placed = copy.pictures.find((entry) => entry.object === 30)?.placements[0];
      if (!placed) throw new Error('No figure');
      return placed;
    };
    expect(problemsAfter((copy) => Object.assign(figure(copy), { page: 99 }))).toEqual([
      'picture 30 is on page 99, which does not exist',
    ]);
    expect(
      problemsAfter((copy) => Object.assign(figure(copy), { box: [43.2, 400, 576, 825.3] })),
    ).toEqual(['picture 30 leaves page 3']);
    expect(
      problemsAfter((copy) => Object.assign(figure(copy), { visible: [0, 217.13, 576, 642.39] })),
    ).toEqual(['the visible part of picture 30 is larger than its box']);
    expect(problemsAfter((copy) => Object.assign(copy.lines[0] ?? {}, { page: 99 }))).toEqual([
      "line 'RESEARCH ARTICLE' is on page 99, which does not exist",
    ]);
  });

  it('applies the crop box and the page rotation to the displayed page', () => {
    const [cropped] = find('usgs-fs06699-crop').pages;
    expect(cropped).toMatchObject({ width: 612, height: 792, mediaBox: [-90, 0, 702, 792] });
    expect(cropped?.stored.cropBox).toEqual([90, 0, 702, 792]);
    const turned = find('usgs-ofr69137-rotated').pages;
    expect(turned.map((page) => page.rotation)).toEqual([270, 270, 270, 180, 90, 270, 270, 270]);
    expect(turned.every((page) => page.height > page.width)).toBe(true);
  });

  it('records a picture used twice, one that is clipped away and a scan without text', () => {
    const places = find('joss-09267').pictures.find((entry) => entry.object === 217)?.placements;
    expect(places?.map((place) => place.visible === null)).toEqual([false, true]);
    const logo = find('copernicus-jsss-10-171-2021').pictures.find((entry) => entry.object === 91);
    expect(logo?.placements).toHaveLength(2);
    expect(logo?.placements[0]?.box).toEqual(logo?.placements[1]?.box);
    const scan = find('usgs-ofr79580-scan');
    expect(scan.pages.every((page) => !page.storedText)).toBe(true);
    expect(scan.lines).toEqual([]);
  });

  it('marks every PDF as a published document or as a conformance file', () => {
    for (const entry of catalog.cases.filter((candidate) => candidate.format.family === 'pdf')) {
      const kinds = ['document.published', 'document.conformance'].filter((feature) =>
        entry.coverage.features.includes(feature),
      );
      expect(kinds, entry.id).toHaveLength(1);
    }
  });
});
