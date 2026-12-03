const namedEntities: Record<string, string> = {
  amp: "&",
  apos: "'",
  gt: ">",
  lt: "<",
  nbsp: " ",
  quot: '"'
};

export function decodeHtmlEntities(input: string): string {
  // Match only the original input so new ampersands are never decoded again.
  return input.replace(
    /&(#x[0-9a-f]+|#[0-9]+|amp|apos|gt|lt|nbsp|quot);/gi,
    (entity, key: string) => {
      const value = key.toLowerCase();
      if (!value.startsWith("#")) return namedEntities[value] ?? entity;

      const hexadecimal = value.startsWith("#x");
      const point = Number.parseInt(value.slice(hexadecimal ? 2 : 1), hexadecimal ? 16 : 10);
      if (point === 0 || point > 0x10ffff || (point >= 0xd800 && point <= 0xdfff)) return entity;
      return String.fromCodePoint(point);
    }
  );
}
