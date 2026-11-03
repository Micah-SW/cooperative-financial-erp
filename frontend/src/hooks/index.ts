import { useState, useEffect } from 'react';

/**
 * Custom hook to debounce a changing value (e.g. search query input).
 */
export function useDebounce<T>(value: T, delay: number): T {
  const [debouncedValue, setDebouncedValue] = useState<T>(value);

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedValue(value);
    }, delay);

    return () => {
      clearTimeout(handler);
    };
  }, [value, delay]);

  return debouncedValue;
}

/**
 * Custom hook to dynamically manage the document title.
 */
export function useDocumentTitle(title: string): void {
  useEffect(() => {
    const prevTitle = document.title;
    document.title = `${title} | Ethiopian Women's Cooperative ERP`;
    return () => {
      document.title = prevTitle;
    };
  }, [title]);
}
