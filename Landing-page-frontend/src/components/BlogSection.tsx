import { ArrowUpRight } from 'lucide-react';
import type { BlogArticle } from '../types';

interface BlogSectionProps {
  articles: BlogArticle[];
  onReadArticle: (article: BlogArticle) => void;
}

export function BlogSection({ articles, onReadArticle }: BlogSectionProps) {
  return (
    <section
      id="blog"
      className="scroll-mt-20 py-20 sm:py-24 bg-[#0b1906] border-t border-white/[0.06]"
    >
      <div className="max-w-[1280px] mx-auto px-5 sm:px-8 lg:px-12">
        <div className="max-w-[600px] mb-11">
          <p className="text-[13.5px] font-medium text-[#95b87e] mb-2.5">
            Project Notes &amp; FAQ
          </p>
          <h2 className="font-display-serif text-[clamp(2rem,3.4vw,2.9rem)] font-semibold leading-[1.09] tracking-[-0.02em] text-[#f5f8f2] text-balance">
            Guides, features, and trust answers
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 lg:gap-7">
          {articles.map((article) => (
            <article
              key={article.id}
              className="group rounded-2xl bg-[#14240e] border border-white/[0.08] overflow-hidden flex flex-col transition-colors duration-200 hover:border-white/[0.18]"
            >
              <button
                type="button"
                onClick={() => onReadArticle(article)}
                className="relative aspect-[4/3] w-full overflow-hidden bg-[#0e2009] text-left focus:outline-none"
              >
                <img
                  src={article.image}
                  alt={article.title}
                  referrerPolicy="no-referrer"
                  className="w-full h-full object-cover transition-transform duration-300 ease-out group-hover:scale-[1.04]"
                />
              </button>

              <div className="p-6 flex flex-col flex-1">
                <div className="flex items-center gap-2 text-[12.5px] text-[#9eb290] mb-3">
                  <span>{article.category}</span>
                  <span aria-hidden="true">·</span>
                  <span>{article.date}</span>
                  <span aria-hidden="true">·</span>
                  <span>{article.readTime}</span>
                </div>

                <h3 className="text-[19px] font-semibold leading-[1.3] text-[#f5f8f2] mb-2.5">
                  {article.title}
                </h3>

                <p className="text-[14px] leading-[1.6] text-[#bac8b0] mb-5 flex-1">
                  {article.excerpt}
                </p>

                <button
                  type="button"
                  onClick={() => onReadArticle(article)}
                  className="inline-flex items-center gap-1.5 text-[14px] font-semibold text-[#e6f0de] hover:text-white transition-colors w-fit focus:outline-none focus-visible:underline"
                >
                  <span>Read Story</span>
                  <ArrowUpRight className="w-4 h-4" />
                </button>
              </div>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
