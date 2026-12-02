import { useEffect, useState } from 'react';

/* One matchMedia listener for `prefers-reduced-motion`, so any component that
   animates or auto-advances can ask the same question the stylesheets ask.
   Returns a boolean that flips live if the user changes the OS setting. */
export default function useReducedMotion() {
  const [reduced, setReduced] = useState(false);

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return undefined;
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const apply = () => setReduced(mq.matches);
    apply();
    mq.addEventListener('change', apply);
    return () => mq.removeEventListener('change', apply);
  }, []);

  return reduced;
}
