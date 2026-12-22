import { Flame, Minus, Plus, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import type { Dish, DishAddon, SpiceLevel } from '../types';
import { calculateAddonTotal, formatCurrency } from '../utils/cart';

interface DishModalProps {
  dish: Dish | null;
  onClose: () => void;
  onAdd: (
    dish: Dish,
    options: {
      quantity: number;
      spiceLevel?: SpiceLevel;
      addons: DishAddon[];
      notes: string;
    }
  ) => void;
}

const SPICE_OPTIONS: SpiceLevel[] = ['Mild', 'Medium', 'Fiery'];

export function DishModal({ dish, onClose, onAdd }: DishModalProps) {
  const [quantity, setQuantity] = useState(1);
  const [spiceLevel, setSpiceLevel] = useState<SpiceLevel>('Mild');
  const [selectedAddonIds, setSelectedAddonIds] = useState<string[]>([]);
  const [notes, setNotes] = useState('');

  useEffect(() => {
    if (dish) {
      setQuantity(1);
      setSpiceLevel(dish.dietary.includes('Spicy') ? 'Medium' : 'Mild');
      setSelectedAddonIds([]);
      setNotes('');
    }
  }, [dish]);

  useEffect(() => {
    if (!dish) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [dish, onClose]);

  if (!dish) return null;

  const selectedAddons = dish.addons.filter((addon) =>
    selectedAddonIds.includes(addon.id)
  );
  const lineTotal =
    (dish.price + calculateAddonTotal(selectedAddons)) * quantity;

  const toggleAddon = (id: string) => {
    setSelectedAddonIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleConfirm = () => {
    onAdd(dish, {
      quantity,
      spiceLevel: dish.spiceSelectable ? spiceLevel : undefined,
      addons: selectedAddons,
      notes,
    });
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 bg-black/72 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="dish-modal-title"
      onClick={onClose}
    >
      <div
        className="relative w-full max-w-[600px] max-h-[90vh] overflow-y-auto rounded-2xl bg-[#12240d] border border-white/[0.14] shadow-[0_32px_90px_rgba(0,0,0,0.65)]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Image */}
        <div className="relative aspect-[16/10] w-full bg-[#0d1d09] overflow-hidden">
          <img
            src={dish.image}
            alt={dish.name}
            referrerPolicy="no-referrer"
            className="w-full h-full object-cover"
          />
          <div
            aria-hidden="true"
            className="absolute inset-0 bg-gradient-to-t from-[#12240d] via-transparent to-black/30"
          />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dish details"
            className="absolute top-4 right-4 w-10 h-10 rounded-xl bg-[#0b1906]/80 hover:bg-[#0b1906] border border-white/15 text-white flex items-center justify-center transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 sm:p-7 -mt-4 relative">
          <div className="flex items-center gap-2 text-[12.5px] text-[#9eb290] mb-2">
            <span>{dish.category}</span>
            <span aria-hidden="true">·</span>
            <span className="tabular-nums">{dish.prepMinutes} min prep</span>
            <span aria-hidden="true">·</span>
            <span className="tabular-nums">{dish.calories} cal</span>
          </div>

          <h2
            id="dish-modal-title"
            className="font-display-serif text-[28px] sm:text-[32px] font-semibold leading-[1.1] text-[#f5f8f2] mb-3"
          >
            {dish.name}
          </h2>
          <p className="text-[14.5px] leading-[1.6] text-[#c2ceb8] mb-6">
            {dish.description}
          </p>

          {/* Spice Selector */}
          {dish.spiceSelectable && (
            <div className="mb-6">
              <div className="flex items-center gap-1.5 text-[13.5px] font-semibold text-[#eef3e8] mb-2.5">
                <Flame className="w-4 h-4 text-[#f48b2d]" aria-hidden="true" />
                <span>Spice Preference</span>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {SPICE_OPTIONS.map((option) => {
                  const active = spiceLevel === option;
                  return (
                    <button
                      key={option}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setSpiceLevel(option)}
                      className={`h-10 rounded-xl text-[13.5px] font-medium border transition-colors ${
                        active
                          ? 'bg-white text-[#102209] border-white font-semibold'
                          : 'bg-[#193013] border-white/[0.1] text-[#c7d3bd] hover:border-white/25 hover:text-white'
                      }`}
                    >
                      {option}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Add-ons */}
          {dish.addons.length > 0 && (
            <div className="mb-6">
              <p className="text-[13.5px] font-semibold text-[#eef3e8] mb-2.5">
                Optional Add-Ons
              </p>
              <div className="space-y-2">
                {dish.addons.map((addon) => {
                  const checked = selectedAddonIds.includes(addon.id);
                  return (
                    <label
                      key={addon.id}
                      className={`flex items-center justify-between gap-3 px-4 py-3 rounded-xl border cursor-pointer transition-colors ${
                        checked
                          ? 'bg-[#223e18] border-[#6ca053] text-white'
                          : 'bg-[#172b11] border-white/[0.08] text-[#cdd8c4] hover:border-white/20'
                      }`}
                    >
                      <span className="flex items-center gap-3 text-[14px]">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleAddon(addon.id)}
                          className="w-4 h-4 accent-[#6aa44d] rounded"
                        />
                        <span>{addon.label}</span>
                      </span>
                      <span className="text-[13.5px] font-medium tabular-nums text-[#dce7d4]">
                        +{formatCurrency(addon.price)}
                      </span>
                    </label>
                  );
                })}
              </div>
            </div>
          )}

          {/* Special Notes */}
          <div className="mb-7">
            <label
              htmlFor="dish-notes"
              className="block text-[13.5px] font-semibold text-[#eef3e8] mb-2"
            >
              Kitchen Instructions
            </label>
            <input
              id="dish-notes"
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Allergies, no scallions, sauce on side..."
              className="w-full h-11 px-3.5 rounded-xl bg-[#0e1f09] border border-white/[0.12] text-[14px] text-[#f4f7f0] placeholder:text-[#7e9072] focus:outline-none focus:border-[#78ab5a]"
            />
          </div>

          {/* Sticky-style bottom action row */}
          <div className="flex items-center gap-3 pt-4 border-t border-white/[0.08]">
            <div className="inline-flex items-center h-12 rounded-xl bg-[#1a3014] border border-white/[0.12] shrink-0">
              <button
                type="button"
                aria-label="Decrease quantity"
                onClick={() => setQuantity((q) => Math.max(1, q - 1))}
                className="w-10 h-full flex items-center justify-center text-white hover:bg-white/10 rounded-l-xl"
              >
                <Minus className="w-4 h-4" />
              </button>
              <span className="min-w-[32px] text-center text-[15px] font-semibold tabular-nums text-white">
                {quantity}
              </span>
              <button
                type="button"
                aria-label="Increase quantity"
                onClick={() => setQuantity((q) => q + 1)}
                className="w-10 h-full flex items-center justify-center text-white hover:bg-white/10 rounded-r-xl"
              >
                <Plus className="w-4 h-4" />
              </button>
            </div>

            <button
              type="button"
              onClick={handleConfirm}
              className="flex-1 h-12 px-5 rounded-xl bg-white text-[#102209] hover:bg-[#e8f1e0] text-[14.5px] font-semibold transition-colors flex items-center justify-between"
            >
              <span>Add to Order</span>
              <span className="tabular-nums">{formatCurrency(lineTotal)}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
