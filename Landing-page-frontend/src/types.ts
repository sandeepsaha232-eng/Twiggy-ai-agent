export type DishCategory =
  | 'All'
  | 'Sushi Rolls'
  | 'Signature Bowls'
  | 'Small Plates'
  | 'Drinks';

export type DietaryTag = 'Vegetarian' | 'Spicy' | 'Chef Pick';

export type SpiceLevel = 'Mild' | 'Medium' | 'Fiery';

export interface DishAddon {
  id: string;
  label: string;
  price: number;
}

export interface Dish {
  id: string;
  name: string;
  category: Exclude<DishCategory, 'All'>;
  description: string;
  price: number;
  prepMinutes: number;
  calories: number;
  image: string;
  dietary: DietaryTag[];
  spiceSelectable?: boolean;
  addons: DishAddon[];
  featured?: boolean;
}

export interface CartItem {
  key: string;
  dishId: string;
  name: string;
  image: string;
  unitPrice: number;
  quantity: number;
  spiceLevel?: SpiceLevel;
  addons: DishAddon[];
  notes: string;
}

export type FulfillmentMode = 'delivery' | 'pickup';
export type PaymentMethod = 'card' | 'cod';

export interface PromoCode {
  code: string;
  discountPercent: number;
  description: string;
  minSubtotal: number;
}

export interface CartTotals {
  itemCount: number;
  subtotal: number;
  discount: number;
  deliveryFee: number;
  tax: number;
  total: number;
  freeDeliveryRemaining: number;
}

export interface CheckoutFormState {
  name: string;
  phone: string;
  address: string;
  postalCode: string;
  paymentMethod: PaymentMethod;
  fulfillment: FulfillmentMode;
}

export interface OrderRecord {
  id: string;
  createdAt: string;
  items: CartItem[];
  totals: CartTotals;
  fulfillment: FulfillmentMode;
  paymentMethod: PaymentMethod;
  customerName: string;
  address: string;
  etaMinutes: number;
  promoCode?: string;
}

export interface BlogArticle {
  id: string;
  category: string;
  readTime: string;
  date: string;
  title: string;
  excerpt: string;
  body: string[];
  featuredDishId: string;
  image: string;
}

export interface UserProfile {
  name: string;
  email: string;
}

export type FaqCategory =
  | 'All'
  | 'Orders & Cart'
  | 'Diet & Safety'
  | 'Pricing & Policies'
  | 'How It Works';

export interface FaqItem {
  id: string;
  category: Exclude<FaqCategory, 'All'>;
  question: string;
  answer: string;
}
