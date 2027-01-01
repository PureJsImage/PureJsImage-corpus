import { describe, expect, it } from 'vitest';
import { loadCatalog } from '../src/catalog/load.js';
import { fromRoot } from '../src/catalog/paths.js';
import { type DocumentBox, loadDocuments } from '../src/purejsimage/documents.js';

const catalog = await loadCatalog();
const documents = await loadDocuments(fromRoot());
const find = (name: string) => {
  const found = documents.find((entry) => entry.caseId === `document/pdf/${name}`);
  if (!found) throw new Error(`No record for ${name}`);
  return found;
};
/** Boxes have two decimals, so one unit of the last place can be lost. */
const inside = ([left, top, right, bottom]: DocumentBox, outer: DocumentBox) =>
  left < right &&
  top < bottom &&
  left >= outer[0] - 0.02 &&
  top >= outer[1] - 0.02 &&
  right <= outer[2] + 0.02 &&
  bottom <= outer[3] + 0.02;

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
      expect(document.pages.map((page) => page.page)).toEqual(document.pages.map((_, i) => i + 1));
    }
  });

  it('keeps every box on its page and every difference within the tolerance', () => {
    for (const { caseId, check, lines, pages, pictures, tolerance } of documents) {
      const sheet = (number: number): DocumentBox => {
        const page = pages[number - 1];
        if (!page) throw new Error(`${caseId} has no page ${number}`);
        return [0, 0, page.width, page.height];
      };
      for (const line of lines) {
        expect(inside(line.box, sheet(line.page)), `${caseId} ${line.text}`).toBe(true);
        expect(line.text.split(/\s+/).length).toBeLessThanOrEqual(15);
      }
      for (const { object, placements } of pictures)
        for (const { box, page, visible } of placements)
          if (visible) {
            expect(inside(visible, box), `${caseId} ${object}`).toBe(true);
            expect(inside(visible, sheet(page)), `${caseId} ${object}`).toBe(true);
          }
      for (const key of ['page', 'picture', 'lineSide', 'lineEdge'] as const)
        expect(check.largestDifference[key]).toBeLessThanOrEqual(tolerance[key]);
    }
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
