import { describe, expect, it } from 'vitest';
import { loadCatalog, selectCollection } from '../src/catalog/load.js';

describe('reader originals', () => {
  it('keeps every reproduction with its peers and separates similar paintings', async () => {
    const pictures = selectCollection(await loadCatalog(), 'painting-matches');
    const groups = new Set(pictures.map((p) => p.coverage.redundancyGroup));
    expect(groups.size).toBeGreaterThanOrEqual(20);
    expect(groups.has(undefined)).toBe(false);
    for (const picture of pictures) {
      expect(picture.assets[0]?.bytes).toBeLessThan(3_000_000);
      const peers = pictures.filter(
        (p) => p.coverage.redundancyGroup === picture.coverage.redundancyGroup && p !== picture,
      );
      expect(peers.length).toBeGreaterThan(0);
      expect(peers.length).toBeLessThan(5);
      for (const peer of peers) {
        expect(picture.relationships).toContainEqual({ type: 'same-work', caseId: peer.id });
      }
      for (const link of picture.relationships ?? []) {
        const other = pictures.find((p) => p.id === link.caseId);
        if (link.type === 'similar-work') expect(peers).not.toContain(other);
        expect(other?.relationships).toContainEqual({ type: link.type, caseId: picture.id });
      }
    }
  });

  it('ties embedded masks to exact byte ranges in licensed PDFs', async () => {
    const readers = selectCollection(await loadCatalog(), 'reader-originals');
    const masks = readers.filter((entry) => entry.format.family === 'jbig2');
    expect(masks.length).toBeGreaterThan(0);
    for (const mask of masks) {
      const link = mask.relationships?.find((item) => item.type === 'embedded-in');
      const parent = readers.find((item) => item.id === link?.caseId);
      expect(parent?.format.family).toBe('pdf');
      expect(parent?.assets[0]?.sha256).toBe(mask.provenance.parentSha256);
      expect(parent?.rights).toEqual(mask.rights);
      const offset = Number(mask.expected.metadata.offset);
      expect(Number.isSafeInteger(offset)).toBe(true);
      expect(offset).toBeGreaterThan(0);
      expect(parent?.assets[0]?.bytes).toBeGreaterThan(offset + Number(mask.assets[0]?.bytes));
    }
  });
});
