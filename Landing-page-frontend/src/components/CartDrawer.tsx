import {
  ArrowLeft,
  CheckCircle2,
  Minus,
  Plus,
  ShoppingBag,
  Tag,
  Trash2,
  X,
} from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { FREE_DELIVERY_THRESHOLD } from '../data/menu';
import type {
  CartItem,
  CheckoutFormState,
  FulfillmentMode,
  OrderRecord,
  PaymentMethod,
  UserProfile,
} from '../types';
import {
  calculateCartTotals,
  formatCurrency,
  validateCheckoutForm,
  validatePromoCode,
} from '../utils/cart';

interface CartDrawerProps {
  open: boolean;
  cart: CartItem[];
  user: UserProfile | null;
  fulfillment: FulfillmentMode;
  appliedPromo?: string;
  onClose: () => void;
  onSetFulfillment: (mode: FulfillmentMode) => void;
  onApplyPromo: (code?: string) => void;
  onUpdateQty: (key: string, delta: number) => void;
  onRemoveItem: (key: string) => void;
  onPlaceOrder: (form: CheckoutFormState) => OrderRecord;
  onBrowseMenu: () => void;
}

type DrawerStep = 'bag' | 'checkout' | 'confirmed';

export function CartDrawer({
  open,
  cart,
  user,
  fulfillment,
  appliedPromo,
  onClose,
  onSetFulfillment,
  onApplyPromo,
  onUpdateQty,
  onRemoveItem,
  onPlaceOrder,
  onBrowseMenu,
}: CartDrawerProps) {
  const [step, setStep] = useState<DrawerStep>('bag');
  const [promoInput, setPromoInput] = useState('');
  const [promoFeedback, setPromoFeedback] = useState<{
    valid: boolean;
    message: string;
  } | null>(null);
  const [confirmedOrder, setConfirmedOrder] = useState<OrderRecord | null>(null);

  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [address, setAddress] = useState('');
  const [postalCode, setPostalCode] = useState('');
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>('card');
  const [errors, setErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    if (open) {
      if (step === 'confirmed') {
        setStep('bag');
        setConfirmedOrder(null);
      }
      if (user && !name) {
        setName(user.name);
      }
    }
  }, [open, user]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const totals = calculateCartTotals(cart, fulfillment, appliedPromo);

  const handleApplyPromo = (e: FormEvent) => {
    e.preventDefault();
    const res = validatePromoCode(promoInput, totals.subtotal);
    setPromoFeedback({ valid: res.valid, message: res.message });
    if (res.valid && res.code) {
      onApplyPromo(res.code);
      setPromoInput('');
    }
  };

  const handleCheckoutSubmit = (e: FormEvent) => {
    e.preventDefault();
    const formState: CheckoutFormState = {
      name,
      phone,
      address,
      postalCode,
      paymentMethod,
      fulfillment,
    };
    const nextErrors = validateCheckoutForm(formState);
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    const order = onPlaceOrder(formState);
    setConfirmedOrder(order);
    setStep('confirmed');
    setErrors({});
    setPromoFeedback(null);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/68 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Order bag and checkout"
      onClick={onClose}
    >
      <div
        className="w-full max-w-[460px] h-full bg-[#10210b] border-l border-white/[0.12] flex flex-col shadow-[-24px_0_64px_rgba(0,0,0,0.55)]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-6 py-5 border-b border-white/[0.08] flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            {step === 'checkout' && (
              <button
                type="button"
                aria-label="Back to bag"
                onClick={() => setStep('bag')}
                className="w-9 h-9 rounded-lg bg-white/[0.06] hover:bg-white/[0.12] text-white flex items-center justify-center transition-colors"
              >
                <ArrowLeft className="w-4 h-4" />
              </button>
            )}
            <div>
              <h2 className="font-display-serif text-[23px] font-semibold leading-none text-[#f5f8f2]">
                {step === 'bag' && 'Your Order'}
                {step === 'checkout' && 'Checkout'}
                {step === 'confirmed' && 'Order Confirmed'}
              </h2>
              {step === 'bag' && (
                <p className="text-[12.5px] text-[#9eb290] mt-1 tabular-nums">
                  {totals.itemCount} {totals.itemCount === 1 ? 'item' : 'items'} in
                  bag
                </p>
              )}
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close order drawer"
            className="w-10 h-10 rounded-xl hover:bg-white/10 text-[#dce6d5] hover:text-white flex items-center justify-center transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        {step === 'confirmed' && confirmedOrder ? (
          <div className="flex-1 overflow-y-auto px-6 py-8 flex flex-col items-center text-center">
            <div className="w-14 h-14 rounded-2xl bg-[#27461b] border border-[#689c4f]/40 flex items-center justify-center mb-5">
              <CheckCircle2 className="w-7 h-7 text-[#9ed27b]" />
            </div>
            <p className="text-[13px] font-medium text-[#95b87e] mb-1 tabular-nums">
              Order {confirmedOrder.id} Confirmed
            </p>
            <h3 className="font-display-serif text-[28px] leading-tight text-[#f5f8f2] mb-3">
              Your kitchen ticket is firing now
            </h3>
            <p className="text-[14.5px] leading-[1.6] text-[#c2ceb8] max-w-sm mb-7">
              Thank you, {confirmedOrder.customerName}. Your{' '}
              {confirmedOrder.fulfillment === 'delivery'
                ? `delivery to ${confirmedOrder.address}`
                : 'counter pickup'}{' '}
              will be ready in approximately{' '}
              <span className="text-white font-semibold tabular-nums">
                {confirmedOrder.etaMinutes} minutes
              </span>
              .
            </p>

            <div className="w-full rounded-2xl bg-[#162910] border border-white/[0.08] p-5 text-left space-y-3 mb-7">
              <div className="flex items-center justify-between text-[13px] text-[#9fb292] pb-2 border-b border-white/[0.08]">
                <span>Receipt Summary</span>
                <span>
                  {confirmedOrder.paymentMethod === 'cod'
                    ? 'Pay on Delivery'
                    : 'Card on File'}
                </span>
              </div>
              {confirmedOrder.items.map((item) => (
                <div
                  key={item.key}
                  className="flex items-start justify-between gap-3 text-[13.5px]"
                >
                  <span className="text-[#e7eee0]">
                    <span className="tabular-nums text-[#a4bc93]">
                      {item.quantity}x
                    </span>{' '}
                    {item.name}
                  </span>
                  <span className="tabular-nums text-[#d6e2cd] shrink-0">
                    {formatCurrency(item.unitPrice * item.quantity)}
                  </span>
                </div>
              ))}
              <div className="pt-3 border-t border-white/[0.08] flex items-center justify-between text-[15px] font-semibold text-white">
                <span>Total</span>
                <span className="tabular-nums">
                  {formatCurrency(confirmedOrder.totals.total)}
                </span>
              </div>
            </div>

            <button
              type="button"
              onClick={onClose}
              className="w-full h-12 rounded-xl bg-white text-[#102209] hover:bg-[#e8f1e0] font-semibold text-[14.5px] transition-colors"
            >
              Done
            </button>
          </div>
        ) : step === 'bag' ? (
          <>
            <div className="flex-1 overflow-y-auto px-6 py-5">
              {/* Fulfillment Switch */}
              <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-[#162810] border border-white/[0.08] mb-5">
                {(['delivery', 'pickup'] as FulfillmentMode[]).map((mode) => {
                  const active = fulfillment === mode;
                  return (
                    <button
                      key={mode}
                      type="button"
                      aria-pressed={active}
                      onClick={() => onSetFulfillment(mode)}
                      className={`h-9 rounded-lg text-[13.5px] font-medium transition-colors ${
                        active
                          ? 'bg-white text-[#102209] font-semibold'
                          : 'text-[#c2ceb8] hover:text-white'
                      }`}
                    >
                      {mode === 'delivery' ? 'Delivery' : 'Pickup'}
                    </button>
                  );
                })}
              </div>

              {cart.length === 0 ? (
                <div className="py-16 text-center flex flex-col items-center">
                  <div className="w-14 h-14 rounded-2xl bg-[#172b11] border border-white/[0.08] flex items-center justify-center mb-4">
                    <ShoppingBag className="w-6 h-6 text-[#9fb292]" />
                  </div>
                  <h3 className="font-display-serif text-2xl text-[#f5f8f2] mb-2">
                    Your bag is empty
                  </h3>
                  <p className="text-[14px] text-[#b4c3a9] max-w-[260px] mb-6">
                    Add maki rolls, ramen bowls, or cold Uji matcha to start an
                    order.
                  </p>
                  <button
                    type="button"
                    onClick={() => {
                      onClose();
                      onBrowseMenu();
                    }}
                    className="h-11 px-6 rounded-xl bg-white text-[#102209] font-semibold text-[14px] hover:bg-[#e8f1e0] transition-colors"
                  >
                    Browse Menu
                  </button>
                </div>
              ) : (
                <>
                  {/* Free delivery indicator */}
                  {fulfillment === 'delivery' && (
                    <div className="mb-5 px-4 py-3 rounded-xl bg-[#182e12] border border-white/[0.08] text-[13px] text-[#cdd9c4]">
                      {totals.freeDeliveryRemaining > 0 ? (
                        <span>
                          Add{' '}
                          <strong className="text-white tabular-nums">
                            {formatCurrency(totals.freeDeliveryRemaining)}
                          </strong>{' '}
                          more for free delivery (orders {formatCurrency(FREE_DELIVERY_THRESHOLD)}+).
                        </span>
                      ) : (
                        <span className="text-[#a6d785] font-medium">
                          Free delivery unlocked for this order.
                        </span>
                      )}
                    </div>
                  )}

                  {/* Line Items */}
                  <ul className="divide-y divide-white/[0.08] mb-6">
                    {cart.map((item) => (
                      <li key={item.key} className="py-4 flex gap-3.5">
                        <img
                          src={item.image}
                          alt={item.name}
                          referrerPolicy="no-referrer"
                          className="w-[72px] h-[72px] rounded-xl object-cover bg-[#182f12] shrink-0"
                        />
                        <div className="flex-1 min-w-0">
                          <div className="flex items-start justify-between gap-2 mb-1">
                            <h3 className="text-[14.5px] font-semibold text-[#f5f8f2] leading-snug">
                              {item.name}
                            </h3>
                            <button
                              type="button"
                              aria-label={`Remove ${item.name}`}
                              onClick={() => onRemoveItem(item.key)}
                              className="text-[#8ea181] hover:text-[#f3a683] transition-colors p-0.5 shrink-0"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>

                          {(item.spiceLevel ||
                            item.addons.length > 0 ||
                            item.notes) && (
                            <p className="text-[12.5px] text-[#9eb290] leading-snug mb-2.5">
                              {[
                                item.spiceLevel ? `${item.spiceLevel} spice` : null,
                                ...item.addons.map((a) => a.label),
                                item.notes ? `“${item.notes}”` : null,
                              ]
                                .filter(Boolean)
                                .join(' · ')}
                            </p>
                          )}

                          <div className="flex items-center justify-between gap-2">
                            <div className="inline-flex items-center h-8 rounded-lg bg-[#193013] border border-white/[0.1]">
                              <button
                                type="button"
                                aria-label={`Decrease quantity of ${item.name}`}
                                onClick={() => onUpdateQty(item.key, -1)}
                                className="w-8 h-full flex items-center justify-center text-white hover:bg-white/10 rounded-l-lg"
                              >
                                <Minus className="w-3.5 h-3.5" />
                              </button>
                              <span className="min-w-[24px] text-center text-[13px] font-semibold tabular-nums text-white">
                                {item.quantity}
                              </span>
                              <button
                                type="button"
                                aria-label={`Increase quantity of ${item.name}`}
                                onClick={() => onUpdateQty(item.key, 1)}
                                className="w-8 h-full flex items-center justify-center text-white hover:bg-white/10 rounded-r-lg"
                              >
                                <Plus className="w-3.5 h-3.5" />
                              </button>
                            </div>
                            <span className="text-[14.5px] font-semibold tabular-nums text-[#f5f8f2]">
                              {formatCurrency(item.unitPrice * item.quantity)}
                            </span>
                          </div>
                        </div>
                      </li>
                    ))}
                  </ul>

                  {/* Promo Code */}
                  <form onSubmit={handleApplyPromo} className="mb-2">
                    <label
                      htmlFor="promo-code-input"
                      className="flex items-center gap-1.5 text-[12.5px] font-medium text-[#b8c7ad] mb-1.5"
                    >
                      <Tag className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>Promo Code (try LUNAFIRST)</span>
                    </label>
                    <div className="flex gap-2">
                      <input
                        id="promo-code-input"
                        type="text"
                        value={promoInput}
                        onChange={(e) => setPromoInput(e.target.value)}
                        placeholder="Enter code"
                        className="flex-1 h-10 px-3.5 rounded-xl bg-[#0d1c08] border border-white/[0.12] text-[13.5px] text-white uppercase placeholder:normal-case placeholder:text-[#7c8e70] focus:outline-none focus:border-[#78ab5a]"
                      />
                      <button
                        type="submit"
                        className="h-10 px-4 rounded-xl bg-[#25401b] border border-white/[0.12] text-[13.5px] font-semibold text-white hover:bg-[#2f5122] transition-colors shrink-0"
                      >
                        Apply
                      </button>
                    </div>
                  </form>
                  {appliedPromo && (
                    <div className="flex items-center justify-between text-[12.5px] text-[#a5d784] mt-1.5">
                      <span>Code {appliedPromo} applied</span>
                      <button
                        type="button"
                        onClick={() => {
                          onApplyPromo(undefined);
                          setPromoFeedback(null);
                        }}
                        className="underline hover:text-white"
                      >
                        Remove
                      </button>
                    </div>
                  )}
                  {promoFeedback && !promoFeedback.valid && (
                    <p className="text-[12.5px] text-[#f3a683] mt-1.5">
                      {promoFeedback.message}
                    </p>
                  )}
                </>
              )}
            </div>

            {/* Footer Totals */}
            {cart.length > 0 && (
              <div className="px-6 py-5 border-t border-white/[0.08] bg-[#0d1c08] space-y-2.5">
                <div className="flex justify-between text-[13.5px] text-[#c2ceb8]">
                  <span>Subtotal</span>
                  <span className="tabular-nums">
                    {formatCurrency(totals.subtotal)}
                  </span>
                </div>
                {totals.discount > 0 && (
                  <div className="flex justify-between text-[13.5px] text-[#a5d784]">
                    <span>Discount ({appliedPromo})</span>
                    <span className="tabular-nums">
                      -{formatCurrency(totals.discount)}
                    </span>
                  </div>
                )}
                <div className="flex justify-between text-[13.5px] text-[#c2ceb8]">
                  <span>
                    {fulfillment === 'delivery' ? 'Delivery fee' : 'Pickup'}
                  </span>
                  <span className="tabular-nums">
                    {totals.deliveryFee === 0
                      ? 'Free'
                      : formatCurrency(totals.deliveryFee)}
                  </span>
                </div>
                <div className="flex justify-between text-[13.5px] text-[#c2ceb8]">
                  <span>Estimated tax</span>
                  <span className="tabular-nums">
                    {formatCurrency(totals.tax)}
                  </span>
                </div>
                <div className="pt-2.5 border-t border-white/[0.08] flex justify-between text-[16.5px] font-semibold text-white">
                  <span>Total</span>
                  <span className="tabular-nums">
                    {formatCurrency(totals.total)}
                  </span>
                </div>

                <button
                  type="button"
                  onClick={() => setStep('checkout')}
                  className="mt-2 w-full h-12 rounded-xl bg-white text-[#102209] hover:bg-[#e8f1e0] font-semibold text-[14.5px] transition-colors flex items-center justify-between px-5"
                >
                  <span>Proceed to Checkout</span>
                  <span className="tabular-nums">
                    {formatCurrency(totals.total)}
                  </span>
                </button>
              </div>
            )}
          </>
        ) : (
          /* Checkout Step */
          <form
            onSubmit={handleCheckoutSubmit}
            noValidate
            className="flex-1 flex flex-col overflow-hidden"
          >
            <div className="flex-1 overflow-y-auto px-6 py-5 space-y-4">
              <div>
                <label
                  htmlFor="checkout-name"
                  className="block text-[13px] font-medium text-[#d4dfcc] mb-1.5"
                >
                  Full Name
                </label>
                <input
                  id="checkout-name"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Your name"
                  className="w-full h-11 px-3.5 rounded-xl bg-[#0d1c08] border border-white/[0.12] text-[14px] text-white placeholder:text-[#7c8e70] focus:outline-none focus:border-[#78ab5a]"
                />
                {errors.name && (
                  <p className="mt-1 text-[12.5px] text-[#f3a683]">{errors.name}</p>
                )}
              </div>

              <div>
                <label
                  htmlFor="checkout-phone"
                  className="block text-[13px] font-medium text-[#d4dfcc] mb-1.5"
                >
                  Phone Number
                </label>
                <input
                  id="checkout-phone"
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="Phone number"
                  className="w-full h-11 px-3.5 rounded-xl bg-[#0d1c08] border border-white/[0.12] text-[14px] text-white placeholder:text-[#7c8e70] focus:outline-none focus:border-[#78ab5a]"
                />
                {errors.phone && (
                  <p className="mt-1 text-[12.5px] text-[#f3a683]">{errors.phone}</p>
                )}
              </div>

              {fulfillment === 'delivery' && (
                <>
                  <div>
                    <label
                      htmlFor="checkout-address"
                      className="block text-[13px] font-medium text-[#d4dfcc] mb-1.5"
                    >
                      Delivery Address
                    </label>
                    <input
                      id="checkout-address"
                      type="text"
                      value={address}
                      onChange={(e) => setAddress(e.target.value)}
                      placeholder="Street address"
                      className="w-full h-11 px-3.5 rounded-xl bg-[#0d1c08] border border-white/[0.12] text-[14px] text-white placeholder:text-[#7c8e70] focus:outline-none focus:border-[#78ab5a]"
                    />
                    {errors.address && (
                      <p className="mt-1 text-[12.5px] text-[#f3a683]">
                        {errors.address}
                      </p>
                    )}
                  </div>

                  <div>
                    <label
                      htmlFor="checkout-postal"
                      className="block text-[13px] font-medium text-[#d4dfcc] mb-1.5"
                    >
                      Postal Code
                    </label>
                    <input
                      id="checkout-postal"
                      type="text"
                      value={postalCode}
                      onChange={(e) => setPostalCode(e.target.value)}
                      placeholder="Postal code"
                      className="w-full h-11 px-3.5 rounded-xl bg-[#0d1c08] border border-white/[0.12] text-[14px] text-white placeholder:text-[#7c8e70] focus:outline-none focus:border-[#78ab5a]"
                    />
                    {errors.postalCode && (
                      <p className="mt-1 text-[12.5px] text-[#f3a683]">
                        {errors.postalCode}
                      </p>
                    )}
                  </div>
                </>
              )}

              <div>
                <p className="text-[13px] font-medium text-[#d4dfcc] mb-2">
                  Payment Method
                </p>
                <div className="grid grid-cols-2 gap-2">
                  {(
                    [
                      { id: 'card', label: 'Card on Order' },
                      { id: 'cod', label: 'Pay on Delivery' },
                    ] as const
                  ).map((method) => {
                    const active = paymentMethod === method.id;
                    return (
                      <button
                        key={method.id}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setPaymentMethod(method.id)}
                        className={`h-11 rounded-xl border text-[13.5px] font-medium transition-colors ${
                          active
                            ? 'bg-white text-[#102209] border-white font-semibold'
                            : 'bg-[#172b11] border-white/[0.1] text-[#cad7c0] hover:border-white/25'
                        }`}
                      >
                        {method.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            <div className="px-6 py-5 border-t border-white/[0.08] bg-[#0d1c08] space-y-3">
              <div className="flex justify-between text-[15.5px] font-semibold text-white">
                <span>Amount Due</span>
                <span className="tabular-nums">
                  {formatCurrency(totals.total)}
                </span>
              </div>
              <button
                type="submit"
                className="w-full h-12 rounded-xl bg-white text-[#102209] hover:bg-[#e8f1e0] font-semibold text-[14.5px] transition-colors"
              >
                Place Order
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
