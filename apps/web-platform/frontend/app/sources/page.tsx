import { redirect } from 'next/navigation';

/**
 * Redirect bare /sources (linked from breadcrumbs) to /sources/all so
 * clicking or Next.js prefetching /sources never yields a 404.
 */
export default function SourcesIndexPage() {
  redirect('/sources/all');
}
