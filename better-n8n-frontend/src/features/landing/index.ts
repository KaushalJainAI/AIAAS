// The landing page's front door. App.tsx imports the page from here and
// nothing deeper (ESLint's FEATURE_BOUNDARY enforces it). The page's words are
// in `content.ts`; the SEO test imports them from there directly.
export { default } from './LandingPage';
