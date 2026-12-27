import "@testing-library/jest-dom/vitest";

// jsdom has no layout engine, so it provides neither of these.
window.matchMedia = (query) =>
  ({ matches: false, media: query, addEventListener() {}, removeEventListener() {} }) as never;
window.scrollTo = () => {};
