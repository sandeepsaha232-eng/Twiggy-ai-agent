import { useRef, type PointerEvent, type ReactNode } from 'react';

interface Card3DProps {
  children: ReactNode;
  className?: string;
  maxTilt?: number;
}

/**
 * Lightweight GPU-composited 3D tilt wrapper with a subtle pointer-tracked
 * specular spotlight. Mutates CSS custom properties directly on the DOM node
 * so pointer movement never triggers React re-renders.
 */
export function Card3D({
  children,
  className = '',
  maxTilt = 5,
}: Card3DProps) {
  const ref = useRef<HTMLDivElement>(null);

  const handlePointerMove = (e: PointerEvent<HTMLDivElement>) => {
    if (e.pointerType !== 'mouse') return;
    const node = ref.current;
    if (!node) return;
    const rect = node.getBoundingClientRect();
    if (!rect.width || !rect.height) return;

    const px = (e.clientX - rect.left) / rect.width;
    const py = (e.clientY - rect.top) / rect.height;
    const rx = (0.5 - py) * 2 * maxTilt;
    const ry = (px - 0.5) * 2 * maxTilt;

    node.style.setProperty('--card-rx', `${rx.toFixed(2)}deg`);
    node.style.setProperty('--card-ry', `${ry.toFixed(2)}deg`);
    node.style.setProperty('--card-mx', `${(px * 100).toFixed(1)}%`);
    node.style.setProperty('--card-my', `${(py * 100).toFixed(1)}%`);
    node.style.setProperty('--card-glow', '1');
  };

  const handlePointerLeave = () => {
    const node = ref.current;
    if (!node) return;
    node.style.setProperty('--card-rx', '0deg');
    node.style.setProperty('--card-ry', '0deg');
    node.style.setProperty('--card-glow', '0');
  };

  return (
    <div
      ref={ref}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      className={`card-3d-tilt relative ${className}`}
    >
      {children}
      <div
        aria-hidden="true"
        className="card-3d-spotlight pointer-events-none absolute inset-0 rounded-[inherit]"
      />
    </div>
  );
}
