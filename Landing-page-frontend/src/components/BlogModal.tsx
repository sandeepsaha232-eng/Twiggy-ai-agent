import { ArrowRight, X } from 'lucide-react';
import { useEffect } from 'react';
import type { BlogArticle, Dish } from '../types';
import { formatCurrency } from '../utils/cart';

interface BlogModalProps {
  article: BlogArticle | null;
  featuredDish?: Dish;
  onClose: () => void;
  onOrderDish: (dish: Dish) => void;
}

export function BlogModal({
  article,
  featuredDish,
  onClose,
  onOrderDish,
}: BlogModalProps) {
  useEffect(() => {
    if (!article) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [article, onClose]);

  if (!article) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 bg-black/74 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="blog-modal-title"
      onClick={onClose}
    >
      <div
        className="relative w-full max-w-[660px] max-h-[88vh] overflow-y-auto rounded-2xl bg-[#12240d] border border-white/[0.14] shadow-[0_32px_90px_rgba(0,0,0,0.65)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="relative aspect-[16/9] w-full overflow-hidden bg-[#0c1c08]">
          <img
            src={article.image}
            alt={article.title}
            referrerPolicy="no-referrer"
            className="w-full h-full object-cover"
          />
          <div
            aria-hidden="true"
            className="absolute inset-0 bg-gradient-to-t from-[#12240d] via-transparent to-black/25"
          />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close article"
            className="absolute top-4 right-4 w-10 h-10 rounded-xl bg-[#0b1906]/85 border border-white/15 text-white flex items-center justify-center hover:bg-[#0b1906]"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 sm:p-8 -mt-6 relative">
          <div className="flex items-center gap-2 text-[12.5px] text-[#9eb290] mb-3">
            <span>{article.category}</span>
            <span aria-hidden="true">·</span>
            <span>{article.date}</span>
            <span aria-hidden="true">·</span>
            <span>{article.readTime}</span>
          </div>

          <h2
            id="blog-modal-title"
            className="font-display-serif text-[28px] sm:text-[34px] leading-[1.12] font-semibold text-[#f5f8f2] mb-5"
          >
            {article.title}
          </h2>

          <div className="space-y-4 text-[15px] leading-[1.7] text-[#c5d1bc] mb-8">
            {article.body.map((paragraph, index) => (
              <p key={index}>{paragraph}</p>
            ))}
          </div>

          {featuredDish && (
            <div className="rounded-xl bg-[#182f12] border border-white/[0.1] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <p className="text-[12px] font-medium text-[#95b87e] mb-1">
                  Featured in this story
                </p>
                <p className="text-[15.5px] font-semibold text-white">
                  {featuredDish.name}{' '}
                  <span className="font-normal text-[#c2ceb8] tabular-nums">
                    · {formatCurrency(featuredDish.price)}
                  </span>
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onOrderDish(featuredDish);
                }}
                className="inline-flex items-center justify-center gap-2 h-10 px-4 rounded-xl bg-white text-[#102209] hover:bg-[#e8f1e0] text-[13.5px] font-semibold whitespace-nowrap shrink-0"
              >
                <span>Order Dish</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
