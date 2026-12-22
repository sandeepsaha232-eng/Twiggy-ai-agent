import { Minus, Plus, Search, SlidersHorizontal, Utensils } from 'lucide-react';
import { useState } from 'react';
import type { CartItem, DietaryTag, Dish, DishCategory } from '../types';
import { filterDishes, formatCurrency } from '../utils/cart';
import { Card3D } from './Card3D';

interface MenuSectionProps {
  dishes: Dish[];
  cart: CartItem[];
  onQuickAdd: (dish: Dish) => void;
  onUpdateQty: (key: string, delta: number) => void;
  onCustomize: (dish: Dish) => void;
}

const CATEGORIES: DishCategory[] = [
  'All',
  'Sushi Rolls',
  'Signature Bowls',
  'Small Plates',
  'Drinks',
];

const DIETARY_FILTERS: Array<DietaryTag | 'All'> = [
  'All',
  'Chef Pick',
  'Vegetarian',
  'Spicy',
];

export function MenuSection({
  dishes,
  cart,
  onQuickAdd,
  onUpdateQty,
  onCustomize,
}: MenuSectionProps) {
  const [category, setCategory] = useState<DishCategory>('All');
  const [dietary, setDietary] = useState<DietaryTag | 'All'>('All');
  const [searchQuery, setSearchQuery] = useState('');
  const [brokenImages, setBrokenImages] = useState<Record<string, boolean>>({});

  const visibleDishes = filterDishes(dishes, category, searchQuery, dietary);

  const getPlainCartItem = (dishId: string): CartItem | undefined =>
    cart.find(
      (item) =>
        item.dishId === dishId && item.addons.length === 0 && !item.notes
    );

  const getDishTotalQty = (dishId: string): number =>
    cart
      .filter((item) => item.dishId === dishId)
      .reduce((sum, item) => sum + item.quantity, 0);

  return (
    <section
      id="menu"
      className="scroll-mt-16 section-forest-surface py-16 sm:py-20 border-t border-white/[0.06]"
    >
      <div className="max-w-[1280px] mx-auto px-5 sm:px-8 lg:px-12">
        {/* Section Header */}
        <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-6 mb-7">
          <div>
            <p className="text-[13.5px] font-medium text-[#95b87e] mb-2.5">
              Synthetic sample catalogue
            </p>
            <h2 className="font-display-serif text-[clamp(2.1rem,3.6vw,3.1rem)] font-semibold leading-[1.08] tracking-[-0.02em] text-[#f5f8f2] text-balance">
              Sample Menu Catalogue
            </h2>
          </div>

          <div className="relative w-full sm:w-[300px]">
            <Search
              className="w-4 h-4 text-[#9fb192] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search rolls, ramen, bowls..."
              aria-label="Search menu dishes"
              className="w-full h-11 pl-10 pr-4 rounded-xl bg-[#162710] border border-white/[0.12] text-[14px] text-[#f4f7f0] placeholder:text-[#8fa084] focus:outline-none focus:border-[#71a455] transition-colors"
            />
          </div>
        </div>

        {/* Category Tabs & Dietary Filter */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-6 mb-6 border-b border-white/[0.08]">
          <div
            role="tablist"
            aria-label="Menu categories"
            className="flex flex-wrap items-center gap-1.5 p-1 bg-[#14250e] border border-white/[0.07] rounded-xl w-fit"
          >
            {CATEGORIES.map((tab) => {
              const active = category === tab;
              return (
                <button
                  key={tab}
                  role="tab"
                  type="button"
                  aria-selected={active}
                  onClick={() => setCategory(tab)}
                  className={`px-4 py-2 rounded-lg text-[13.5px] font-medium transition-colors whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/60 ${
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

          <div className="flex flex-wrap items-center gap-2">
            <SlidersHorizontal
              className="w-4 h-4 text-[#9cb08f] mr-1 hidden sm:inline"
              aria-hidden="true"
            />
            {DIETARY_FILTERS.map((tag) => {
              const active = dietary === tag;
              return (
                <button
                  key={tag}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setDietary(tag)}
                  className={`px-3 py-1.5 rounded-lg text-[13px] font-medium transition-colors border whitespace-nowrap shrink-0 ${
                    active
                      ? 'bg-[#2a4a1e] border-[#6ca053] text-white'
                      : 'bg-transparent border-white/[0.1] text-[#b9c8ae] hover:text-white hover:border-white/25'
                  }`}
                >
                  {tag === 'All' ? 'All Diets' : tag}
                </button>
              );
            })}
          </div>
        </div>

        {/* Dish Grid or Empty State */}
        {visibleDishes.length === 0 ? (
          <div className="rounded-2xl bg-[#152610] border border-white/[0.08] py-16 px-6 text-center">
            <p className="font-display-serif text-2xl text-[#f5f8f2] mb-2">
              No dishes match your filter
            </p>
            <p className="text-[14.5px] text-[#b8c6ae] mb-6">
              Try clearing your search or choosing another menu category.
            </p>
            <button
              type="button"
              onClick={() => {
                setCategory('All');
                setDietary('All');
                setSearchQuery('');
              }}
              className="h-10 px-5 rounded-xl bg-white text-[#102209] text-[14px] font-semibold hover:bg-[#e8f1e0] transition-colors"
            >
              Reset Filters
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 lg:gap-7">
            {visibleDishes.map((dish) => {
              const totalQty = getDishTotalQty(dish.id);
              const plainItem = getPlainCartItem(dish.id);
              const isBroken = brokenImages[dish.id];

              return (
                <Card3D key={dish.id} maxTilt={4} className="rounded-2xl h-full">
                  <article
                    data-testid={`dish-card-${dish.id}`}
                    className="group h-full rounded-2xl bg-gradient-to-b from-[#182b12] to-[#12220d] border border-white/[0.08] card-sheen overflow-hidden flex flex-col transition-colors duration-200 hover:border-white/[0.18]"
                  >
                  {/* Image container */}
                  <button
                    type="button"
                    onClick={() => onCustomize(dish)}
                    aria-label={`Customize ${dish.name}`}
                    className="relative aspect-[4/3] w-full overflow-hidden bg-[#0e2009] text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-white/60"
                  >
                    {!isBroken ? (
                      <img
                        src={dish.image}
                        alt={dish.name}
                        referrerPolicy="no-referrer"
                        onError={() =>
                          setBrokenImages((prev) => ({
                            ...prev,
                            [dish.id]: true,
                          }))
                        }
                        className="w-full h-full object-cover transition-transform duration-300 ease-out group-hover:scale-[1.035]"
                      />
                    ) : (
                      <div className="w-full h-full flex flex-col items-center justify-center bg-[#183111] text-[#c7d4bc] gap-2">
                        <Utensils className="w-7 h-7 opacity-70" />
                        <span className="text-sm font-medium">{dish.name}</span>
                      </div>
                    )}
                    <div
                      aria-hidden="true"
                      className="absolute inset-0 bg-gradient-to-t from-[#0b1906]/55 via-transparent to-transparent pointer-events-none"
                    />
                  </button>

                  {/* Body */}
                  <div className="p-6 flex flex-col flex-1">
                    {/* Clean unboxed metadata */}
                    <div className="flex items-center gap-2 text-[12.5px] text-[#9eb290] mb-2">
                      <span>{dish.category}</span>
                      <span aria-hidden="true">·</span>
                      <span className="tabular-nums">{dish.prepMinutes} min</span>
                      {dish.dietary.length > 0 && (
                        <>
                          <span aria-hidden="true">·</span>
                          <span className="text-[#c9dab9]">{dish.dietary[0]}</span>
                        </>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={() => onCustomize(dish)}
                      className="text-left focus:outline-none focus-visible:underline"
                    >
                      <h3 className="text-[19px] font-semibold tracking-[-0.01em] text-[#f5f8f2] group-hover:text-white mb-2">
                        {dish.name}
                      </h3>
                    </button>

                    <p className="text-[14px] leading-[1.6] text-[#bac8b0] mb-6 flex-1">
                      {dish.description}
                    </p>

                    {/* Price + Actions */}
                    <div className="pt-4 border-t border-white/[0.08] flex items-center justify-between gap-3">
                      <span className="text-[18px] font-semibold tabular-nums text-[#f5f8f2]">
                        {formatCurrency(dish.price)}
                      </span>

                      <div className="flex items-center gap-2">
                        {totalQty > 0 && plainItem ? (
                          <div className="inline-flex items-center h-10 rounded-xl bg-[#244019] border border-[#5f8e48]/50">
                            <button
                              type="button"
                              aria-label={`Remove one ${dish.name}`}
                              onClick={() => onUpdateQty(plainItem.key, -1)}
                              className="w-9 h-full flex items-center justify-center text-[#f4f7f0] hover:bg-white/10 rounded-l-xl transition-colors"
                            >
                              <Minus className="w-3.5 h-3.5" />
                            </button>
                            <span
                              className="min-w-[26px] text-center text-[13.5px] font-semibold tabular-nums text-white"
                              aria-label={`Quantity of ${dish.name}: ${totalQty}`}
                            >
                              {totalQty}
                            </span>
                            <button
                              type="button"
                              aria-label={`Add one more ${dish.name}`}
                              onClick={() => onUpdateQty(plainItem.key, 1)}
                              className="w-9 h-full flex items-center justify-center text-[#f4f7f0] hover:bg-white/10 rounded-r-xl transition-colors"
                            >
                              <Plus className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => onQuickAdd(dish)}
                            className="inline-flex items-center justify-center gap-1.5 h-10 px-4 rounded-xl bg-white text-[#102209] hover:bg-[#e7f0df] text-[13.5px] font-semibold transition-colors whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/80"
                          >
                            <Plus className="w-3.5 h-3.5" strokeWidth={2.5} />
                            <span>
                              Add{totalQty > 0 ? ` (${totalQty})` : ''}
                            </span>
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                  </article>
                </Card3D>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
