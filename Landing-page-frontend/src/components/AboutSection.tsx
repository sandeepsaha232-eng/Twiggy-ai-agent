import { ArrowRight } from 'lucide-react';
import { ABOUT_STATS } from '../data/menu';

interface AboutSectionProps {
  onOrderNow: () => void;
}

export function AboutSection({ onOrderNow }: AboutSectionProps) {
  return (
    <section
      id="about"
      className="relative overflow-hidden scroll-mt-20 py-20 sm:py-24 bg-[#0f2209] border-t border-white/[0.06]"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-28 right-[-6%] w-[460px] h-[460px] rounded-full bg-[radial-gradient(circle,rgba(98,154,58,0.16)_0%,rgba(34,74,18,0.06)_48%,transparent_72%)] blur-3xl ambient-orb-b"
      />
      <div className="relative max-w-[1280px] mx-auto px-5 sm:px-8 lg:px-12">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-14 items-stretch">
          {/* Editorial Photo */}
          <div className="lg:col-span-6 relative rounded-2xl overflow-hidden border border-white/[0.08] bg-[#14280e] min-h-[320px]">
            <img
              src="/src/assets/images/dish_jade_dumplings_1797851007533.jpg"
              alt="Hand-folded jade spinach dumplings steaming inside a woven bamboo basket"
              referrerPolicy="no-referrer"
              className="w-full h-full object-cover"
            />
            <div
              aria-hidden="true"
              className="absolute inset-0 bg-gradient-to-t from-[#0b1906]/55 via-transparent to-transparent pointer-events-none"
            />
          </div>

          {/* Story Copy + Adjacent Proof Numbers */}
          <div className="lg:col-span-6 flex flex-col justify-center">
            <p className="text-[13.5px] font-medium text-[#95b87e] mb-3">
              About Twiggy Genie
            </p>
            <h2 className="font-display-serif text-[clamp(2rem,3.4vw,3rem)] font-semibold leading-[1.09] tracking-[-0.02em] text-[#f5f8f2] text-balance mb-5">
              Food ordering, reimagined with intelligence.
            </h2>
            <p className="text-[15.5px] leading-[1.7] text-[#c2ceb8] mb-5">
              Twiggy Genie is an AI-powered food-ordering project designed to
              simplify everyday decisions. Describe cravings, budgets, dietary
              restrictions, and delivery needs in your own words. Our mission is
              to make ordering simpler, smarter, more personalized, and
              transparent—so Genie assists, and you decide.
            </p>
            <p className="text-[15.5px] leading-[1.7] text-[#b4c3a9] mb-9">
              The project combines an AI agent, Model Context Protocol (MCP)
              connections for restaurant, menu, cart, and order tools, real-time
              tool visibility, and human-in-the-loop approval before checkout.
              The catalogue is synthetic, price comparisons and coupons are
              simulated, and payment integration plus some live-model
              evaluations are still pending—not guarantees of a live service.
            </p>

            {/* Capability highlights adjacent to claim */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-6 pt-7 pb-8 border-y border-white/[0.1] mb-8">
              {ABOUT_STATS.map((stat) => (
                <div key={stat.value}>
                  <div className="font-display-serif text-[26px] font-semibold text-[#f5f8f2] leading-none mb-2">
                    {stat.value}
                  </div>
                  <p className="text-[13px] leading-[1.45] text-[#b0c0a5]">
                    {stat.label}
                  </p>
                </div>
              ))}
            </div>

            <div>
              <button
                type="button"
                onClick={onOrderNow}
                className="inline-flex items-center gap-2.5 h-12 px-6 rounded-xl bg-white text-[#102209] hover:bg-[#e8f1e0] text-[14.5px] font-semibold transition-colors whitespace-nowrap"
              >
                <span>Browse Sample Catalogue</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
