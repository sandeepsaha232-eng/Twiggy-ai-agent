import { Check } from 'lucide-react';
import { useEffect, useState } from 'react';
import { AboutSection } from './components/AboutSection';
import { AuthModal } from './components/AuthModal';
import { BlogModal } from './components/BlogModal';
import { BlogSection } from './components/BlogSection';
import { CartDrawer } from './components/CartDrawer';
import { ContactSection } from './components/ContactSection';
import { DishModal } from './components/DishModal';
import { FaqSection } from './components/FaqSection';
import { Hero } from './components/Hero';
import { MenuSection } from './components/MenuSection';
import { Navbar } from './components/Navbar';
import { BLOG_ARTICLES, DISHES, FAQ_ITEMS } from './data/menu';
import type {
  BlogArticle,
  CartItem,
  CheckoutFormState,
  Dish,
  DishAddon,
  FulfillmentMode,
  OrderRecord,
  SpiceLevel,
  UserProfile,
} from './types';
import {
  addItemToCart,
  calculateCartTotals,
  generateOrderId,
  removeCartItem,
  updateCartItemQty,
} from './utils/cart';

const STORAGE_CART = 'luna_east_cart_v1';
const STORAGE_ORDERS = 'luna_east_orders_v1';
const landingPreview = import.meta.env.VITE_TWIGGY_LANDING_ONLY === 'true';
const previewMessage = 'Genie sign-in and ordering are unavailable in this landing preview.';

function readStorage<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

export default function App() {
  const [cart, setCart] = useState<CartItem[]>(() =>
    readStorage<CartItem[]>(STORAGE_CART, [])
  );
  const [user, setUser] = useState<UserProfile | null>(null);
  const [orders, setOrders] = useState<OrderRecord[]>(() =>
    readStorage<OrderRecord[]>(STORAGE_ORDERS, [])
  );

  const [fulfillment, setFulfillment] = useState<FulfillmentMode>('delivery');
  const [appliedPromo, setAppliedPromo] = useState<string | undefined>(undefined);
  const [activeSection, setActiveSection] = useState<string>('home');

  const [cartOpen, setCartOpen] = useState(false);
  const [authOpen, setAuthOpen] = useState(false);
  const [activeDish, setActiveDish] = useState<Dish | null>(null);
  const [activeArticle, setActiveArticle] = useState<BlogArticle | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_CART, JSON.stringify(cart));
    } catch {
      // ignore storage errors
    }
  }, [cart]);

  useEffect(() => {
    if (landingPreview) return;
    const token = sessionStorage.getItem('twiggyToken');
    if (!token) return;
    const controller = new AbortController();
    fetch('/api/profile', {
      headers: { Authorization: `Bearer ${token}` },
      signal: controller.signal,
    })
      .then(async (response) => {
        if (response.ok) {
          const profile: UserProfile = await response.json();
          if (!controller.signal.aborted) setUser(profile);
        } else if (response.status === 401 && !controller.signal.aborted) {
          sessionStorage.removeItem('twiggyToken');
        }
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_ORDERS, JSON.stringify(orders));
    } catch {
      // ignore storage errors
    }
  }, [orders]);

  useEffect(() => {
    const sectionIds = ['home', 'features', 'menu', 'about', 'blog', 'faq', 'contact'];
    const handleScroll = () => {
      const scrollMarker = window.scrollY + 180;
      let current = 'home';
      for (const id of sectionIds) {
        const el = document.getElementById(id);
        if (el && el.offsetTop <= scrollMarker) {
          current = id === 'menu' ? 'home' : id;
        }
      }
      setActiveSection(current);
    };
    handleScroll();
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 2600);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const showToast = (message: string) => setToast(message);

  const navigateTo = (sectionId: string) => {
    const target = document.getElementById(sectionId);
    if (target) {
      target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  const handleQuickAdd = (dish: Dish) => {
    if (landingPreview) return showToast(previewMessage);
    setCart((prev) => addItemToCart(prev, dish, { quantity: 1 }));
    showToast(`Added ${dish.name} to order`);
  };

  const handleCustomAdd = (
    dish: Dish,
    options: {
      quantity: number;
      spiceLevel?: SpiceLevel;
      addons: DishAddon[];
      notes: string;
    }
  ) => {
    if (landingPreview) return showToast(previewMessage);
    setCart((prev) => addItemToCart(prev, dish, options));
    showToast(`Added ${options.quantity}x ${dish.name} to order`);
  };

  const handleUpdateQty = (key: string, delta: number) => {
    setCart((prev) => updateCartItemQty(prev, key, delta));
  };

  const handleRemoveItem = (key: string) => {
    setCart((prev) => removeCartItem(prev, key));
  };

  const handlePlaceOrder = (form: CheckoutFormState): OrderRecord => {
    const totals = calculateCartTotals(cart, form.fulfillment, appliedPromo);
    const record: OrderRecord = {
      id: generateOrderId(orders.length),
      createdAt: new Date().toISOString(),
      items: cart,
      totals,
      fulfillment: form.fulfillment,
      paymentMethod: form.paymentMethod,
      customerName: form.name.trim(),
      address:
        form.fulfillment === 'delivery'
          ? `${form.address.trim()}, ${form.postalCode.trim()}`
          : 'Pickup location [TBD]',
      etaMinutes: form.fulfillment === 'delivery' ? 28 : 16,
      promoCode: appliedPromo,
    };

    setOrders((prev) => [record, ...prev]);
    setCart([]);
    setAppliedPromo(undefined);
    return record;
  };

  const cartCount = cart.reduce((sum, item) => sum + item.quantity, 0);
  const featuredDishForArticle = activeArticle
    ? DISHES.find((d) => d.id === activeArticle.featuredDishId)
    : undefined;

  return (
    <div className="min-h-screen bg-[#0b1906] text-[#f4f7f0] overflow-x-hidden">
      <Navbar
        activeSection={activeSection}
        cartCount={cartCount}
        user={user}
        onNavigate={navigateTo}
        onOpenCart={() => landingPreview ? showToast(previewMessage) : setCartOpen(true)}
        onOpenAuth={() => landingPreview ? showToast(previewMessage) : setAuthOpen(true)}
      />

      <main>
        <Hero
          landingPreview={landingPreview}
          onGetStarted={() => {
            if (landingPreview) navigateTo('menu');
            else if (user) window.location.assign('/genie');
            else setAuthOpen(true);
          }}
          onExploreFeatures={() => navigateTo('features')}
          onSelectSignatureDish={() => setActiveDish(DISHES[0])}
        />

        <MenuSection
          dishes={DISHES}
          cart={cart}
          onQuickAdd={handleQuickAdd}
          onUpdateQty={handleUpdateQty}
          onCustomize={(dish) => setActiveDish(dish)}
        />

        <AboutSection onOrderNow={() => navigateTo('menu')} />

        <BlogSection
          articles={BLOG_ARTICLES}
          onReadArticle={(article) => setActiveArticle(article)}
        />

        <FaqSection items={FAQ_ITEMS} />
      </main>

      <ContactSection onNavigate={navigateTo} />

      {/* Overlays */}
      <DishModal
        dish={activeDish}
        onClose={() => setActiveDish(null)}
        onAdd={handleCustomAdd}
      />

      <CartDrawer
        open={cartOpen}
        cart={cart}
        user={user}
        fulfillment={fulfillment}
        appliedPromo={appliedPromo}
        onClose={() => setCartOpen(false)}
        onSetFulfillment={setFulfillment}
        onApplyPromo={setAppliedPromo}
        onUpdateQty={handleUpdateQty}
        onRemoveItem={handleRemoveItem}
        onPlaceOrder={handlePlaceOrder}
        onBrowseMenu={() => navigateTo('menu')}
      />

      <BlogModal
        article={activeArticle}
        featuredDish={featuredDishForArticle}
        onClose={() => setActiveArticle(null)}
        onOrderDish={(dish) => setActiveDish(dish)}
      />

      <AuthModal
        open={authOpen}
        user={user}
        orders={orders}
        onClose={() => setAuthOpen(false)}
        onLogout={async () => {
          const token = sessionStorage.getItem('twiggyToken');
          sessionStorage.removeItem('twiggyToken');
          setUser(null);
          if (token) {
            await fetch('/api/auth/logout', {
              method: 'POST',
              headers: { Authorization: `Bearer ${token}` },
            }).catch(() => {});
          }
          showToast('Signed out');
        }}
      />

      {/* Subtle Toast Confirmation */}
      {toast && (
        <div
          role="status"
          aria-live="polite"
          className="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#f4f7f0] text-[#102209] text-[13.5px] font-semibold shadow-[0_14px_34px_rgba(0,0,0,0.45)]"
        >
          <Check className="w-4 h-4 text-[#2f6d19]" strokeWidth={2.5} />
          <span>{toast}</span>
        </div>
      )}
    </div>
  );
}
