/** First thing a keyboard user reaches: jump past the header straight to the content. */
export default function SkipLink() {
  return (
    <a
      href="#main"
      className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded-md focus:bg-hud-primary focus:px-4 focus:py-2 focus:font-medium focus:text-hud-bg"
    >
      Skip to main content
    </a>
  );
}
