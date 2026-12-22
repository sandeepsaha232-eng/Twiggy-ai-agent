import {
  FREE_DELIVERY_THRESHOLD,
  PROMO_CODES,
  STANDARD_DELIVERY_FEE,
  TAX_RATE,
} from '../data/menu';
import type {
  CartItem,
  CartTotals,
  CheckoutFormState,
  DietaryTag,
  Dish,
  DishAddon,
  DishCategory,
  FulfillmentMode,
  SpiceLevel,
} from '../types';

export function formatCurrency(amount: number): string {
  return `$${amount.toFixed(2)}`;
}

export function buildCartItemKey(
  dishId: string,
  spiceLevel: SpiceLevel | undefined,
  addons: DishAddon[],
  notes: string
): string {
  const sortedAddons = [...addons]
    .map((addon) => addon.id)
    .sort()
    .join(',');
  return `${dishId}::${spiceLevel ?? 'none'}::${sortedAddons}::${notes.trim().toLowerCase()}`;
}

export function calculateAddonTotal(addons: DishAddon[]): number {
  return addons.reduce((sum, addon) => sum + addon.price, 0);
}

export function addItemToCart(
  cart: CartItem[],
  dish: Dish,
  options: {
    quantity?: number;
    spiceLevel?: SpiceLevel;
    addons?: DishAddon[];
    notes?: string;
  } = {}
): CartItem[] {
  const quantity = Math.max(1, options.quantity ?? 1);
  const addons = options.addons ?? [];
  const spiceLevel = dish.spiceSelectable ? options.spiceLevel ?? 'Mild' : undefined;
  const notes = (options.notes ?? '').trim();
  const key = buildCartItemKey(dish.id, spiceLevel, addons, notes);
  const unitPrice = roundCurrency(dish.price + calculateAddonTotal(addons));

  const existing = cart.find((item) => item.key === key);
  if (existing) {
    return cart.map((item) =>
      item.key === key ? { ...item, quantity: item.quantity + quantity } : item
    );
  }

  return [
    ...cart,
    {
      key,
      dishId: dish.id,
      name: dish.name,
      image: dish.image,
      unitPrice,
      quantity,
      spiceLevel,
      addons,
      notes,
    },
  ];
}

export function updateCartItemQty(
  cart: CartItem[],
  key: string,
  delta: number
): CartItem[] {
  return cart
    .map((item) =>
      item.key === key ? { ...item, quantity: item.quantity + delta } : item
    )
    .filter((item) => item.quantity > 0);
}

export function removeCartItem(cart: CartItem[], key: string): CartItem[] {
  return cart.filter((item) => item.key !== key);
}

export function roundCurrency(value: number): number {
  return Math.round(value * 100) / 100;
}

export function validatePromoCode(
  rawCode: string,
  subtotal: number
): { valid: boolean; code?: string; discountPercent: number; message: string } {
  const normalized = rawCode.trim().toUpperCase();
  if (!normalized) {
    return { valid: false, discountPercent: 0, message: 'Enter a promo code first.' };
  }

  const promo = PROMO_CODES.find((entry) => entry.code === normalized);
  if (!promo) {
    return { valid: false, discountPercent: 0, message: 'Promo code not recognized.' };
  }

  if (subtotal < promo.minSubtotal) {
    return {
      valid: false,
      discountPercent: 0,
      message: `${promo.code} requires a ${formatCurrency(promo.minSubtotal)} subtotal.`,
    };
  }

  return {
    valid: true,
    code: promo.code,
    discountPercent: promo.discountPercent,
    message: `${promo.code} applied — ${promo.discountPercent}% off.`,
  };
}

export function calculateCartTotals(
  cart: CartItem[],
  fulfillment: FulfillmentMode,
  appliedPromoCode?: string
): CartTotals {
  const itemCount = cart.reduce((sum, item) => sum + item.quantity, 0);
  const subtotal = roundCurrency(
    cart.reduce((sum, item) => sum + item.unitPrice * item.quantity, 0)
  );

  let discount = 0;
  if (appliedPromoCode) {
    const check = validatePromoCode(appliedPromoCode, subtotal);
    if (check.valid) {
      discount = roundCurrency((subtotal * check.discountPercent) / 100);
    }
  }

  const discountedSubtotal = Math.max(0, roundCurrency(subtotal - discount));
  const deliveryFee =
    itemCount === 0 || fulfillment === 'pickup' || discountedSubtotal >= FREE_DELIVERY_THRESHOLD
      ? 0
      : STANDARD_DELIVERY_FEE;
  const tax = roundCurrency(discountedSubtotal * TAX_RATE);
  const total = roundCurrency(discountedSubtotal + deliveryFee + tax);
  const freeDeliveryRemaining =
    fulfillment === 'pickup' || discountedSubtotal >= FREE_DELIVERY_THRESHOLD
      ? 0
      : roundCurrency(FREE_DELIVERY_THRESHOLD - discountedSubtotal);

  return {
    itemCount,
    subtotal,
    discount,
    deliveryFee,
    tax,
    total,
    freeDeliveryRemaining,
  };
}

export function filterDishes(
  dishes: Dish[],
  category: DishCategory,
  searchQuery: string,
  dietaryFilter: DietaryTag | 'All'
): Dish[] {
  const query = searchQuery.trim().toLowerCase();
  return dishes.filter((dish) => {
    const matchesCategory = category === 'All' || dish.category === category;
    const matchesDietary =
      dietaryFilter === 'All' || dish.dietary.includes(dietaryFilter);
    const matchesQuery =
      !query ||
      dish.name.toLowerCase().includes(query) ||
      dish.description.toLowerCase().includes(query) ||
      dish.category.toLowerCase().includes(query);
    return matchesCategory && matchesDietary && matchesQuery;
  });
}

export function validateCheckoutForm(
  form: CheckoutFormState
): Record<string, string> {
  const errors: Record<string, string> = {};
  if (form.name.trim().length < 2) {
    errors.name = 'Please enter your full name.';
  }
  const phoneDigits = form.phone.replace(/\D/g, '');
  if (phoneDigits.length < 7) {
    errors.phone = 'Enter a valid phone number.';
  }
  if (form.fulfillment === 'delivery') {
    if (form.address.trim().length < 6) {
      errors.address = 'Enter a complete street address.';
    }
    if (form.postalCode.trim().length < 4) {
      errors.postalCode = 'Enter a valid postal code.';
    }
  }
  return errors;
}

export function validateContactForm(input: {
  name: string;
  email: string;
  message: string;
}): Record<string, string> {
  const errors: Record<string, string> = {};
  if (input.name.trim().length < 2) {
    errors.name = 'Please enter your name.';
  }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(input.email.trim())) {
    errors.email = 'Please enter a valid email address.';
  }
  if (input.message.trim().length < 10) {
    errors.message = 'Please share a few more details (at least 10 characters).';
  }
  return errors;
}

export function validateAuthForm(input: {
  mode: 'login' | 'signup';
  name: string;
  email: string;
  password: string;
}): Record<string, string> {
  const errors: Record<string, string> = {};
  if (input.mode === 'signup' && (input.name.trim().length < 2 || input.name.trim().length > 100)) {
    errors.name = 'Enter a name between 2 and 100 characters.';
  }
  if (input.email.trim().length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(input.email.trim())) {
    errors.email = 'Enter a valid email address.';
  }
  if (!input.password) {
    errors.password = 'Enter your password.';
  } else if (input.password.length > 128 || (input.mode === 'signup' && input.password.length < 8)) {
    errors.password = 'Use a password between 8 and 128 characters.';
  }
  return errors;
}

export function generateOrderId(sequenceCount: number): string {
  const number = 1042 + sequenceCount;
  return `LE-${number}`;
}
