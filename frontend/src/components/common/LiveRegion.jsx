/** Invisible text that screen readers announce when it changes (for example "Reply complete."). */
export default function LiveRegion({ message }) {
  return (
    <div role="status" aria-live="polite" aria-atomic="true" className="sr-only">
      {message}
    </div>
  );
}
