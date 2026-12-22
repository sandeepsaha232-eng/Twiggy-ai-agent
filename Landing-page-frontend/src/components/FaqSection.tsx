import { ChevronDown } from 'lucide-react';
import { useState } from 'react';
import type { FaqCategory, FaqItem } from '../types';

interface FaqSectionProps {
  items: FaqItem[];
}

const FAQ_CATEGORIES: FaqCategory[] = [
  'All',
  'Orders & Cart',
  'Diet & Safety',
  'Pricing & Policies',
  'How It Works',
];

export function FaqSection({ items }: FaqSectionProps) {
  const [category, setCategory] = useState<FaqCategory>('All');
  const [openId, setOpenId] = useState<string | null>(items[0]?.id ?? null);

  const visibleItems =
    category === 'All'
      ? items
      : items.filter((item) => item.category === category);

  const toggleItem = (id: string) => {
    setOpenId((prev) => (prev === id ? null : id));
  };

  return (
    <section
      id="faq"
      className="relative overflow-hidden scroll-mt-20 py-20 sm:py-24 bg-[#0f2209] border-t border-white/[0.06]"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 left-[-6%] w-[440px] h-[440px] rounded-full bg-[radial-gradient(circle,rgba(98,154,58,0.14)_0%,rgba(34,74,18,0.05)_48%,transparent_72%)] blur-3xl ambient-orb-a"
      />

      <div className="relative max-w-[1280px] mx-auto px-5 sm:px-8 lg:px-12">
        <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-6 mb-10">
          <div className="max-w-[560px]">
            <p className="text-[13.5px] font-medium text-[#95b87e] mb-2.5">
              Trust, Safety &amp; FAQ
            </p>
            <h2 className="font-display-serif text-[clamp(2rem,3.4vw,2.9rem)] font-semibold leading-[1.09] tracking-[-0.02em] text-[#f5f8f2] text-balance">
              How can we help?
            </h2>
          </div>

          <div
            role="tablist"
            aria-label="FAQ categories"
            className="flex flex-wrap items-center gap-1.5 p-1 bg-[#14250e] border border-white/[0.07] rounded-xl w-fit"
          >
            {FAQ_CATEGORIES.map((tab) => {
              const active = category === tab;
              return (
                <button
                  key={tab}
                  role="tab"
                  type="button"
                  aria-selected={active}
                  onClick={() => {
                    setCategory(tab);
                    const nextItems =
                      tab === 'All'
                        ? items
                        : items.filter((item) => item.category === tab);
                    if (!nextItems.some((item) => item.id === openId)) {
                      setOpenId(nextItems[0]?.id ?? null);
                    }
                  }}
                  className={`px-3.5 py-2 rounded-lg text-[13px] font-medium transition-colors whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/60 ${
                    active
                      ? 'bg-white text-[#102209] font-semibold shadow-sm'
                      : 'text-[#c2ceb8] hover:text-white'
                  }`}
                >
                  {tab}
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3.5 items-start">
          {[0, 1].map((colIndex) => (
            <div key={colIndex} className="flex flex-col gap-3.5">
              {visibleItems
                .filter((_, idx) => idx % 2 === colIndex)
                .map((item) => {
                  const isOpen = openId === item.id;
                  const panelId = `faq-panel-${item.id}`;
                  const triggerId = `faq-trigger-${item.id}`;

                  return (
                    <div
                      key={item.id}
                      className={`rounded-2xl border transition-colors duration-200 ${
                        isOpen
                          ? 'bg-[#182d12] border-[#6ca053]/40'
                          : 'bg-[#14240e] border-white/[0.08] hover:border-white/[0.16]'
                      }`}
                    >
                      <h3>
                        <button
                          id={triggerId}
                          type="button"
                          aria-expanded={isOpen}
                          aria-controls={panelId}
                          onClick={() => toggleItem(item.id)}
                          className="w-full px-5 sm:px-6 py-4.5 flex items-center justify-between gap-4 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-white/60 rounded-2xl"
                        >
                          <span className="text-[15px] sm:text-[15.5px] font-semibold leading-[1.35] text-[#f5f8f2]">
                            {item.question}
                          </span>
                          <ChevronDown
                            className={`w-4 h-4 text-[#95b87e] shrink-0 transition-transform duration-200 ${
                              isOpen ? 'rotate-180' : ''
                            }`}
                            strokeWidth={2}
                            aria-hidden="true"
                          />
                        </button>
                      </h3>

                      {isOpen && (
                        <div
                          id={panelId}
                          role="region"
                          aria-labelledby={triggerId}
                          className="px-5 sm:px-6 pb-5 pt-0"
                        >
                          <p className="text-[14px] leading-[1.65] text-[#c2ceb8] pt-3 border-t border-white/[0.08]">
                            {item.answer}
                          </p>
                        </div>
                      )}
                    </div>
                  );
                })}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
